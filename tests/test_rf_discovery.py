"""Offline RF Core DNS-SD tests; replace socket creation before exercising public APIs."""

import importlib.util
from pathlib import Path
import socket
import struct
import unittest
from unittest.mock import MagicMock, patch


spec = importlib.util.spec_from_file_location(
    'rf_discovery', Path(__file__).resolve().parents[1] / 'runtime' / 'rf_discovery.py')
rf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rf)

IP = '192.168.1.45'
ADDR = socket.inet_aton(IP)
FP = 'AB12' * 16
INSTANCE = (b'Core.one',) + rf._SERVICE
HOST = (b'core', b'local')
PACKET = rf._answer(INSTANCE, HOST, ADDR, 9876, FP, 120)
EXPECTED = [dict(name='Core.one', ip=IP, port=9876, fingerprint=FP.lower())]


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.sock = MagicMock()
        self.sock.__enter__.return_value = self.sock
        for mock in (patch.object(rf.socket, 'socket', return_value=self.sock),
                     patch.object(rf, '_interfaces', return_value=[ADDR])):
            mock.start()
            self.addCleanup(mock.stop)

    def browse(self, *packets):
        clock = [0.0]
        incoming = iter(packets)

        def recv(size):
            packet = next(incoming, None)
            if packet is None:
                clock[0] += 1
                raise socket.timeout
            if isinstance(packet, tuple):
                return packet
            return packet[:size], (IP, 5353)

        self.sock.recvfrom.side_effect = recv
        with patch.object(rf.time, 'monotonic', side_effect=lambda: clock[0]):
            return rf.discover()

    def test_advertise_browse_and_close(self):
        self.sock.recvfrom.side_effect = socket.timeout
        handle = rf.advertise('Core.one', IP, 9876, FP)
        handle.close()
        handle.close()
        self.sock.close.assert_called_once()
        sends = self.sock.sendto.call_args_list
        packet, group = sends[0].args
        goodbye = sends[-1].args[0]
        self.assertEqual(group, ('224.0.0.251', 5353))
        self.assertEqual(self.browse(packet, packet), EXPECTED)
        self.assertEqual(self.browse(packet, goodbye), [])
        self.assertEqual(self.sock.sendto.call_args.args[0],
                         b'\0\0\0\0\0\1' + bytes(6) + b'\x07_rfcore\x04_tcp\x05local\0\0\x0c\0\1')

    def test_compressed_ptr_and_split_additionals(self):
        service = b'\x07_rfcore\x04_tcp\x05local\0'
        ptr = (struct.pack('!6H', 0, 0x8400, 0, 1, 0, 0) + service
               + struct.pack('!HHIH', 12, 1, 120, 11) + b'\x08Core.one\xc0\x0c')
        rest = struct.pack('!6H', 0, 0x8400, 0, 0, 0, 3) + PACKET[12+len(service)+10+len(rf._wire(INSTANCE)):]
        self.assertEqual(self.browse(rest, ptr), EXPECTED)
        self.assertEqual(self.browse((rest, ('10.0.0.1', 5353)), ptr), [])

    def test_ignore_untrusted_or_invalid_records(self):
        invalid = [PACKET[:n] for n in range(len(PACKET))]
        invalid += [PACKET + bytes(9001), PACKET[:12] + b'\xc0\x0c',
                    PACKET.replace(FP.lower().encode(), b'z' * 64),
                    PACKET.replace(b'Core.one', b'Core\x1bone'),
                    PACKET.replace(ADDR, socket.inet_aton('10.1.1.1')),
                    (PACKET, (IP, 1234)), (PACKET, ('8.8.8.8', 5353)),
                    PACKET.replace(b'_rfcore', b'_rfcorx')]
        for packet in invalid:
            self.assertEqual(self.browse(packet), [])
        self.assertEqual(self.browse(*invalid, PACKET), EXPECTED)

    def test_answer_queries_with_rate_limit(self):
        with patch.object(rf.threading, 'Thread'):
            handle = rf.advertise('Core.one', IP, 9876, FP)
        packets = iter([rf._query((b'unrelated', b'local'), rf._ANY),
                        rf._query(rf._SERVICE, rf._PTR), rf._query(INSTANCE, rf._TXT)])

        def recv(size):
            packet = next(packets, None)
            if packet is None:
                handle._stop.set()
                raise socket.timeout
            return packet, (IP, 5353)

        self.sock.recvfrom.side_effect = recv
        with patch.object(rf.time, 'monotonic', side_effect=[0, 1, 3, 3.1, 3.2]):
            handle._run()
        # Initial announcement, one repeat, then one response to two queries.
        self.assertEqual(self.sock.sendto.call_count, 3)

    def test_reject_invalid_inputs_before_network(self):
        for args in [('a'*64, IP, 80, FP), ('bad\n', IP, 80, FP), ('x', IP, 0, FP),
                     ('x', IP, 80, 'secret'), ('x', '127.0.0.1', 80, FP),
                     ('x', '8.8.8.8', 80, FP), ('x', '::1', 80, FP)]:
            with self.assertRaises(ValueError):
                rf.advertise(*args)
        self.assertEqual(rf.discover(0), [])
        with self.assertRaises(ValueError):
            rf.discover(float('nan'))
        rf.socket.socket.assert_not_called()


if __name__ == '__main__':
    unittest.main()
