"""IPv4 mDNS for RF Core on Linux. Verify discovered fingerprints independently."""

import fcntl
import ipaddress
import math
import re
import socket
import struct
import threading
import time


_GROUP = ('224.0.0.251', 5353)
_SERVICE = (b'_rfcore', b'_tcp', b'local')
_PRIVATE = tuple(map(ipaddress.IPv4Network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')))
_MAX_PACKET = 9000
_A, _PTR, _TXT, _SRV, _ANY = 1, 12, 16, 33, 255


def _private(ip):
    address = ipaddress.IPv4Address(ip)
    return any(address in network for network in _PRIVATE)


def _interfaces(sock):
    for _, name in socket.if_nameindex():
        try:
            # Linux SIOCGIFADDR returns sockaddr_in at offset 16 in ifreq.
            data = fcntl.ioctl(sock.fileno(), 0x8915, struct.pack('256s', name.encode()))
        except OSError:
            continue
        if _private(data[20:24]):
            yield data[20:24]


def _join(sock, interfaces):
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(('', 5353))
    sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
    for interface in interfaces:
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                        socket.inet_aton(_GROUP[0]) + interface)


def _wire(labels):
    return b''.join(bytes([len(label)]) + label for label in labels) + b'\0'


def _query(owner, kind):
    return struct.pack('!6H', 0, 0, 1, 0, 0, 0) + _wire(owner) + struct.pack('!HH', kind, 1)


def _answer(instance, host, address, port, fingerprint, ttl):
    def rr(owner, kind, data):
        cls = 1 if kind == _PTR else 0x8001
        return _wire(owner) + struct.pack('!HHIH', kind, cls, ttl, len(data)) + data

    txt = b'fingerprint=' + fingerprint.lower().encode('ascii')
    return b''.join((struct.pack('!6H', 0, 0x8400, 0, 4, 0, 0),
                     rr(_SERVICE, _PTR, _wire(instance)),
                     rr(instance, _SRV, struct.pack('!HHH', 0, 0, port) + _wire(host)),
                     rr(instance, _TXT, bytes([len(txt)]) + txt),
                     rr(host, _A, address)))


def _name(packet, pos):
    labels = []
    resume = None
    size = 1
    for _ in range(128):
        length = packet[pos]
        if not length:
            return tuple(labels), resume or pos + 1
        if length >= 192:
            target = ((length & 63) << 8) | packet[pos + 1]
            if not 12 <= target < pos:
                raise ValueError('bad DNS pointer')
            resume = resume or pos + 2
            pos = target
            continue
        size += length + 1
        if length > 63 or size > 255:
            raise ValueError('bad DNS label')
        labels.append(packet[pos + 1:pos + 1 + length])
        pos += length + 1
    raise ValueError('too many DNS labels or pointers')


def _fingerprint(data):
    found = None
    while data:
        end = data[0] + 1
        if end > len(data):
            raise ValueError('truncated TXT')
        key, _, value = data[1:end].partition(b'=')
        if key.lower() == b'fingerprint':
            if found or not re.fullmatch(rb'[0-9a-fA-F]{64}', value):
                raise ValueError('invalid fingerprint')
            found = value.decode('ascii').lower()
        data = data[end:]
    return found


def _canonical(labels):
    return tuple(label.lower() for label in labels)


def _parse(packet, response):
    if len(packet) > _MAX_PACKET:
        return []
    _, flags, nq, na, ns, nr = struct.unpack_from('!6H', packet)
    if flags & 0xf80f != (0x8000 if response else 0) or nq + na + ns + nr > 128:
        return []
    pos = 12
    items = []
    for _ in range(nq):
        owner, pos = _name(packet, pos)
        kind, cls = struct.unpack_from('!HH', packet, pos)
        pos += 4
        if not response and cls & 0x7fff in (1, _ANY):
            items.append((_canonical(owner), kind))
    if not response:
        return items
    for _ in range(na + ns + nr):
        owner, pos = _name(packet, pos)
        kind, cls, ttl, length = struct.unpack_from('!HHIH', packet, pos)
        start = pos + 10
        pos = start + length
        if pos > len(packet):
            raise ValueError('truncated DNS record')
        owner = _canonical(owner)
        if cls & 0x7fff != 1:
            continue
        if kind == _PTR and owner == _SERVICE:
            target, end = _name(packet, start)
            if end != pos or _canonical(target[1:]) != _SERVICE:
                continue
            owner = _canonical(target)
            value = target[0].decode('utf8')
            if not value.isprintable() or not value.strip():
                continue
        elif kind == _SRV and owner[1:] == _SERVICE:
            port, = struct.unpack_from('!H', packet, start + 4)
            host, end = _name(packet, start + 6)
            if not port or end != pos or _canonical(host[-1:]) != (b'local',):
                continue
            value = (_canonical(host), port)
        elif kind == _TXT and owner[1:] == _SERVICE and length <= 1300:
            value = _fingerprint(packet[start:pos])
            if not value:
                continue
        elif kind == _A and length == 4:
            value = socket.inet_ntoa(packet[start:pos])
        else:
            continue
        items.append((owner, kind, ttl, value))
    return items


def _receive(sock, response):
    try:
        packet, (ip, port) = sock.recvfrom(_MAX_PACKET + 1)
        if port == 5353 and _private(ip):
            return ip, _parse(packet, response)
    except (socket.timeout, ValueError, IndexError, struct.error):
        pass
    return None, []


class _Advertisement:
    def __init__(self, instance, host, address, port, fingerprint):
        self._stop = threading.Event()
        self._questions = {(_canonical(owner), kind) for owner, kinds in (
            (_SERVICE, (_PTR, _ANY)), (instance, (_SRV, _TXT, _ANY)), (host, (_A, _ANY)))
            for kind in kinds}
        args = instance, host, address, port, fingerprint
        self._packet = _answer(*args, ttl=120)
        self._goodbye = _answer(*args, ttl=0)
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            _join(self._sock, [address])
            self._sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, address)
            self._sock.settimeout(0.2)
            self._sock.sendto(self._packet, _GROUP)
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()
        except BaseException:
            self._sock.close()
            raise

    def _run(self):
        last = time.monotonic()
        refresh = last + 1
        pending = False
        while not self._stop.is_set():
            try:
                _, questions = _receive(self._sock, False)
                pending |= bool(self._questions.intersection(questions))
                now = time.monotonic()
                if now >= refresh or (pending and now - last >= 1):
                    last, refresh, pending = now, now + 60, False
                    self._sock.sendto(self._packet, _GROUP)
            except OSError:
                self._stop.wait(0.2)

    def close(self):
        if self._stop.is_set():
            return
        self._stop.set()
        self._thread.join()
        try:
            self._sock.sendto(self._goodbye, _GROUP)
        except OSError:
            pass
        finally:
            self._sock.close()


def advertise(name, ip, port, fingerprint):
    """Publish on the specified local RFC1918 interface until handle.close()."""
    if not isinstance(name, str) or not name.strip() or not name.isprintable() or len(name.encode()) > 63:
        raise ValueError('expected a printable DNS-SD instance label')
    if not isinstance(ip, str) or not _private(ip):
        raise ValueError('expected an RFC1918 IPv4 address')
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('invalid TCP port')
    if not isinstance(fingerprint, str) or not re.fullmatch('[a-fA-F0-9]{64}', fingerprint):
        raise ValueError('expected a SHA256 fingerprint')
    host = (b'rfcore-' + ip.replace('.', '-').encode(), b'local')
    return _Advertisement((name.encode(),) + _SERVICE, host, socket.inet_aton(ip), port, fingerprint)


def discover(seconds=2.0):
    """Browse private IPv4 interfaces. Results are unauthenticated hints."""
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError('invalid discovery timeout')
    if not seconds:
        return []
    cache = {}
    deadline = time.monotonic() + seconds
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        interfaces = set(_interfaces(sock))
        if not interfaces:
            return []
        _join(sock, interfaces)
        next_query = 0
        while (now := time.monotonic()) < deadline:
            sock.settimeout(min(deadline - now, 1.0))
            if now >= next_query:
                for interface in interfaces:
                    sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, interface)
                    sock.sendto(_query(_SERVICE, _PTR), _GROUP)
                next_query = now + 1
            ip, records = _receive(sock, True)
            for owner, kind, ttl, value in records:
                key = ip, owner, kind
                if kind == _A and value != ip:
                    continue
                if not ttl:
                    cache.pop(key, None)
                elif key in cache or len(cache) < 1024:
                    cache[key] = (time.monotonic() + ttl, value)

    now = time.monotonic()
    live = {key: value for key, (until, value) in cache.items() if until > now}
    results = []
    for (ip, instance, kind), name in live.items():
        if kind != _PTR:
            continue
        srv = live.get((ip, instance, _SRV))
        fingerprint = live.get((ip, instance, _TXT))
        if srv and fingerprint and (ip, srv[0], _A) in live:
            results.append(dict(name=name, ip=ip, port=srv[1], fingerprint=fingerprint))
    return sorted(results, key=lambda item: (item['name'], item['ip'], item['port']))
