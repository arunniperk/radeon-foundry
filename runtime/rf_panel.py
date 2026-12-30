"""Standalone GTK front end for the synchronous RF Connect controller."""

from ipaddress import IPv4Address, IPv4Network
from threading import Lock, Thread
from time import time

import gi
import os
import sys

gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GdkPixbuf, GLib, Pango


CSS = b'''
#rf, #rf viewport { background:#16171c; color:#f6f5f4; font:11pt sans-serif; }
#rf label {color:#f6f5f4;}
#rf .title {font-size:17pt; font-weight:800;}
#rf .section {font-size:13pt; font-weight:bold;}
#rf .hint {color:#c3c6d1; font-size:10pt;}
#rf .notice {color:#ff96ab;}
#rf .key {font-family:monospace; color:#ffbdca;}
#rf .pin {font: bold 28pt monospace; letter-spacing: 3px;}
#rf .active {color:#85e1b2; font-weight:bold;}
#rf .pairing {background:#22242d; border:1px solid #3c3f4d; border-radius:10px; padding:14px;}
#rf .fingerprint {font:10pt monospace; color:#c3c6d1;}
#rf button, #rf entry {background:#30323c; color:white; border:1px solid #444752;
    box-shadow:none; text-shadow:none; padding:6px 11px; border-radius:6px;}
#rf entry {background:#202127; caret-color:white;}
#rf button:hover {background:#414452;}
#rf button:checked {background:#562634; border-color:#ff5475;}
#rf .primary, #rf switch:checked, #rf check:checked {background:#be1338; color:white;}
#rf .primary:hover {background:#df2045;}
#rf button:disabled, #rf entry:disabled {opacity:0.5;}
#rf *:focus {outline:2px solid #ffc0ca; outline-offset:-3px;}
'''


def box(*widgets, vertical=False):
    group = Gtk.Box(spacing=10, orientation=Gtk.Orientation.VERTICAL if vertical
                    else Gtk.Orientation.HORIZONTAL)
    for widget in widgets:
        group.add(widget)
    return group


def label(text='', style='hint', selectable=False):
    item = Gtk.Label(label=text, xalign=0, selectable=selectable, wrap=True,
                     max_width_chars=72)
    item.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    item.get_style_context().add_class(style)
    return item


def button(text, action, primary=False):
    item = Gtk.Button.new_with_mnemonic(text)
    item.connect('clicked', lambda _: action())
    if primary:
        item.get_style_context().add_class('primary')
    return item


def entry(title, value='', width=16):
    item = Gtk.Entry(text=value, width_chars=width, placeholder_text=title)
    item.get_accessible().set_name(title)
    return item


def description(info):
    return f"{info['name']}   {info['ip']}:{info['port']}"


class Panel:
    def __init__(self, controller, client_only):
        self.c = controller
        self.lock = Lock()
        self.busy = self.polling = self.running = self.closed = False
        self.expiry = 0
        self.window = Gtk.Window(title='Radeon Foundry')
        self.window.set_name('rf')
        self.window.set_border_width(20)
        self.window.set_default_size(780, 610)
        self.window.set_position(Gtk.WindowPosition.CENTER)
        self.window.connect('delete-event', self.close)
        self.window.connect('destroy', self.destroy)
        self.style = Gtk.CssProvider()
        self.style.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(self.window.get_screen(), self.style, 800)

        self.pages = Gtk.Stack(homogeneous=False)
        self.modes = Gtk.StackSwitcher(stack=self.pages, homogeneous=True)
        self.server_only = '--settings' in sys.argv and not client_only
        if self.server_only:
            self.pages.add_named(self.server_page(),'server')
            self.pages.add_named(self.live,'sharing')
        elif not client_only:
            local = box(label('Run on this computer', 'section'),
                        label('Use your GPU and local model library. You can enable LAN access in Settings.'),
                        box(button('_Open Control Center', self.launch_local, True)), vertical=True)
            self.pages.add_titled(local, 'local', 'Local')
        if not self.server_only:self.pages.add_titled(self.remote_page(), 'remote', 'Remote Client')
        self.pages.connect('notify::visible-child', self.changed)
        self.scroll = scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.add(self.pages)
        self.notice = label('', 'notice', True)
        self.notice.set_hexpand(True)
        self.quit = button('_Close', self.close)
        footer = box(self.notice, button('_Minimize', self.window.iconify), self.quit)
        heading=label('Radeon Foundry' + ('  /  Remote Client' if client_only else '  /  LAN Access' if self.server_only else '   ·   0.5'),'title')
        heading.set_hexpand(True)
        self.online=label('●  LAN active','active')
        self.window.add(box(box(heading,self.online), self.modes, scroll, footer, vertical=True))
        self.window.show_all()
        self.online.hide()
        self.modes.set_visible(not client_only and not self.server_only)
        if self.server_only:
            self.live.hide()
        else:
            self.verify.hide()
            self.saved_row.hide()
            self.found.hide()
        self.timer = GLib.timeout_add(500, self.tick)
        self.changed()

    def call(self, message, work, done=None, *, poll=False, failed=None):
        # Serialize controller access, but leave the UI usable during status checks.
        if self.busy or self.closed or (poll and self.polling):
            return
        if poll:
            self.polling = True
        else:
            self.busy = True
            self.notice.set_text(message)
            self.pages.set_sensitive(False)
            self.modes.set_sensitive(False)
            self.quit.set_sensitive(False)

        def finish(result, error):
            if self.closed:
                return
            if poll:
                self.polling = False
                if self.busy or not self.running:
                    return
            else:
                self.busy = False
                self.pages.set_sensitive(True)
                self.modes.set_sensitive(not self.running)
                self.quit.set_sensitive(True)
                self.notice.set_text('Minimize to keep sharing on this network.' if self.running else '')
            if error:
                target = self.queue if poll else self.notice
                target.set_text(error)
                if failed:
                    failed()
            elif done:
                done(result)

        def worker():
            try:
                with self.lock:
                    result = work()
            except Exception as exc:
                GLib.idle_add(finish, None, str(exc) or type(exc).__name__)
            else:
                GLib.idle_add(finish, result, None)

        Thread(target=worker, daemon=True).start()

    def changed(self, *_):
        self.notice.set_text('')
        page = self.pages.get_visible_child_name()
        if page == 'server':
            self.lan.set_active(False)
            self.call('Checking local addresses…', self.c.addresses, self.addresses)
        elif page == 'local':
            self.window.resize(780,300)
            self.notice.set_text('Your choice is remembered. Change it in Settings.')
        elif page == 'remote':
            self.window.resize(780,610)
            self.reset_identity()
            self.call('Checking saved connection…', self.c.saved, self.saved)

    def destroy(self, *_):
        self.closed = True
        GLib.source_remove(self.timer)
        Gtk.StyleContext.remove_provider_for_screen(self.window.get_screen(), self.style)
        if Gtk.main_level():
            Gtk.main_quit()

    def close(self, *_):
        if self.busy:
            return True
        if self.running:
            if self.confirm('Stop the server and close RF Connect?',
                            'Minimize the window to keep serving devices.', 'Stop and close'):
                self.stop(True)
        else:
            self.window.destroy()
        return True

    def confirm(self, title, detail, action):
        dialog = Gtk.MessageDialog(transient_for=self.window, modal=True, text=title)
        dialog.format_secondary_text(detail)
        dialog.add_button('Cancel', Gtk.ResponseType.CANCEL)
        dialog.add_button(action, Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        accepted = dialog.run() == Gtk.ResponseType.OK
        dialog.destroy()
        return accepted

    def launch_local(self):
        self.launch('local', self.c.local)

    def launch(self, mode, action):
        def run():
            action()
            if not os.getenv('RF_PREVIEW'):
                try:self.c.remember(mode)
                except OSError:pass  # The workspace already launched; never open a duplicate.
        self.window.hide()
        self.call('Opening Control Center…',run,lambda _:self.window.destroy(),failed=lambda: self.window.show())

    def server_page(self):
        self.lan = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.lan.get_accessible().set_name('LAN Access')
        self.bind = Gtk.ComboBoxText.new_with_entry()
        self.bind.get_child().get_accessible().set_name('Local private IPv4')
        self.bind_port = entry('Server port', '11442', 6)
        self.start_btn = button('_Start server', self.start, True)
        self.start_btn.set_sensitive(False)
        self.lan.connect('notify::active', lambda s, _: self.start_btn.set_sensitive(s.get_active()))
        self.setup = box(box(label('LAN Access', 'section'), self.lan),
                         label('Enable LAN Access on a trusted network, then start the server.'),
                         box(label('Private IPv4'), self.bind, label('Port'), self.bind_port,
                             self.start_btn), vertical=True)
        self.endpoint = label('', 'section', True)
        self.endpoint.set_hexpand(True)
        self.server_key = label('', 'fingerprint', True)
        self.queue = label()
        self.queue.set_hexpand(True)
        self.devices = box(vertical=True)
        self.pin = label('', 'pin', True)
        self.remaining = label()
        self.qr = Gtk.Image()
        self.uri = ''
        self.credential = box(self.pin,self.remaining,vertical=True)
        self.copy_btn=button('Copy pairing link', self.copy_invite)
        self.instructions=label('Create a single-use code for a trusted device.')
        self.instructions.set_max_width_chars(42)
        info=box(label('Pair a device','section'),self.instructions,self.credential,
                 box(button('_New code',self.issue,True),self.copy_btn),vertical=True)
        info.set_hexpand(True)
        info.set_valign(Gtk.Align.CENTER)
        pairing=box(info,self.qr)
        pairing.get_style_context().add_class('pairing')
        self.live = box(box(self.endpoint, button('Copy API URL', self.copy_url), button('S_top server', self.stop)),
                        self.server_key, pairing,
                        box(label('Paired devices', 'section'), self.queue,button('_Export agent credentials…',self.export)),
                        self.devices, vertical=True)
        return self.setup

    def addresses(self, values):
        self.bind.remove_all()
        for value in values:
            self.bind.append_text(value)
        if values:
            self.bind.set_active(0)

    def start(self):
        if not self.lan.get_active():
            return
        try:
            ip = IPv4Address(self.bind.get_child().get_text().strip())
            port = int(self.bind_port.get_text())
            if not 1024 <= port <= 65535 or not any(ip in IPv4Network(net) for net in
                    ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')):
                raise ValueError
        except ValueError:
            self.notice.set_text('Enter a private local IPv4 address and port 1024–65535.')
            return
        self.call('Starting server…', lambda: self.c.start(str(ip), port), self.started)

    def started(self, info):
        self.api_url=f"https://{info['ip']}:{info['port']}/v1"
        self.running = True
        self.modes.hide()
        self.online.show()
        self.endpoint.set_text(description(info))
        self.server_key.set_text('Fingerprint: ' + info['fingerprint'])
        self.quit.set_label('Stop and _close')
        self.clear_code()
        self.live.show()
        self.pages.set_visible_child_name('sharing')
        self.scroll.get_vadjustment().set_value(0)
        self.notice.set_text('Minimize to keep sharing on this network.')
        self.previous = None
        self.queue.set_text('Checking queue…')
        self.next_poll = 0
        self.tick()

    def copy_invite(self):
        if self.uri and time()<self.expiry:
            from gi.repository import Gdk
            Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(self.uri,-1)
            self.notice.set_text('Private pairing link copied. Share only with the intended device.')

    def copy_url(self):
        from gi.repository import Gdk
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(self.api_url,-1)
        self.notice.set_text('API URL copied. Use Export agent credentials for the key and certificate.')

    def stop(self, closing=False):
        def stopped(_):
            self.running = False
            self.clear_code()
            if closing:
                self.window.destroy()
                return
            self.online.hide()
            self.pages.set_visible_child_name('server')
            self.live.hide()
            self.lan.set_active(False)
            self.modes.set_sensitive(True)
            self.quit.set_label('_Close')
            for child in self.devices.get_children():
                child.destroy()
        self.call('Stopping server…', self.c.stop, stopped)

    def tick(self):
        if self.running:
            now = time()
            if self.expiry:
                seconds = int(self.expiry - now)
                if seconds <= 0:
                    self.clear_code()
                else:
                    self.remaining.set_text(f'Single use   ·   Expires in {seconds//60}:{seconds%60:02d}')
            if now >= self.next_poll and not self.busy and not self.polling:
                self.next_poll = now + 2
                self.call('', self.c.status, self.status, poll=True)
        return True

    def status(self, info):
        if self.expiry and not info.get('pairing',True):self.clear_code()
        self.queue.set_text(f"{info['queue']} queued" if info['queue'] else 'Queue empty')
        devices = info['devices']
        # Preserve keyboard focus across refreshes, including last-seen updates.
        keys = [(d['id'], d['name'], d['switch']) for d in devices]
        if self.previous != keys:
            self.previous = keys
            for child in self.devices.get_children():
                child.destroy()
            if not devices:
                self.devices.add(label('No paired devices yet.'))
            self.last_seen = []
            for device,(uid, name, allowed) in zip(devices,keys):
                seen = label()
                self.last_seen.append(seen)
                who = label(f'{name}  ·  {uid}', 'hint', True)
                who.set_hexpand(True)
                check = Gtk.CheckButton(label='Allow model switching', active=allowed)
                check.set_sensitive(not device.get('agent'))
                check.grant_handler = check.connect('toggled', self.grant, uid)
                revoke = button('Revoke', lambda i=uid, n=name: self.revoke(i, n))
                self.devices.add(box(box(who, seen, vertical=True), check, revoke))
            self.devices.show_all()
        for seen, device in zip(self.last_seen, devices):
            last=device['last']
            seen.set_text(('Last seen: '+GLib.DateTime.new_from_unix_local(last).format('%H:%M:%S')) if last else 'No requests yet')

    def grant(self, check, uid):
        allowed = check.get_active()

        def restore():
            with check.handler_block(check.grant_handler):
                check.set_active(not allowed)

        self.next_poll = 0
        self.call('Updating permission…', lambda: self.c.grant(uid, allowed), failed=restore)

    def revoke(self, uid, name):
        if self.confirm('Revoke device access?', f'{name}  ·  {uid}', 'Revoke'):
            self.next_poll = 0
            self.call('Revoking access…', lambda: self.c.revoke(uid))

    def clear_code(self):
        self.expiry = 0
        self.pin.set_text('')
        self.uri=''
        self.copy_btn.hide()
        self.instructions.set_text('Create a single-use code for a trusted device.')
        self.qr.clear()
        self.credential.hide()

    def issue(self):
        self.clear_code()

        def issued(data):
            self.expiry = data['expires']
            self.pin.set_text(str(data['code']))
            self.uri=data['uri']
            self.copy_btn.show()
            self.next_poll=0
            self.instructions.set_text('On the other computer, choose Remote Client. Enter the PIN or use the QR code.')
            self.credential.show()
            if data.get('png'):
                try:
                    image = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(data['png']), 192, 192, True)
                    self.qr.set_from_pixbuf(image)
                except GLib.Error:
                    self.notice.set_text('QR image unavailable. Use the PIN or copy the QR text.')
            self.tick()
        self.call('Creating pairing code…', self.c.issue, issued)

    def choose(self, folder=False):
        dialog = Gtk.FileChooserDialog(title='Choose a private folder' if folder else 'Open QR PNG',
                                       transient_for=self.window, modal=True,
                                       action=Gtk.FileChooserAction.SELECT_FOLDER if folder
                                       else Gtk.FileChooserAction.OPEN)
        dialog.add_buttons('Cancel', Gtk.ResponseType.CANCEL, 'Select' if folder else 'Open',
                           Gtk.ResponseType.OK)
        if not folder:
            png = Gtk.FileFilter()
            png.set_name('PNG image')
            png.add_mime_type('image/png')
            dialog.add_filter(png)
        path = dialog.get_filename() if dialog.run() == Gtk.ResponseType.OK else None
        dialog.destroy()
        return path

    def export(self):
        path = self.choose(True)
        if path:
            self.next_poll = 0
            self.call('Exporting credentials…', lambda: self.c.export(path), self.notice.set_text)

    def remote_page(self):
        self.saved_name = label('', 'section')
        self.saved_name.set_hexpand(True)
        self.saved_row = box(self.saved_name, button('Check server',self.check_server), button('_Launch saved remote', self.launch_remote, True),
                             button('_Forget', self.forget))
        self.name = entry('Device name', GLib.get_host_name())
        self.ip = entry('Server IPv4')
        self.port = entry('Port', '11442', 6)
        self.found = Gtk.ComboBoxText()
        self.found.connect('changed', self.select_server)
        self.qr_text = entry('Paste full QR text', width=26)
        self.qr_text.set_hexpand(True)
        self.qr_text.set_visibility(False)
        self.identity = label('', 'key', True)
        self.match = Gtk.CheckButton(label='I compared the full fingerprint with the server and it matches')
        self.code = entry('Pairing PIN')
        self.match.connect('toggled', self.can_pair)
        self.code.connect('changed', self.can_pair)
        self.name.connect('changed', self.can_pair)
        self.pair_btn = button('_Pair device', self.pair, True)
        self.verify = box(self.identity, self.match, box(self.code, self.pair_btn), vertical=True)
        for field in (self.ip, self.port, self.qr_text):
            field.connect('changed', self.reset_identity)
        self.target = None
        return box(label('Use another computer’s GPU', 'section'),
                   label('Chat with a paired desktop. No local engine setup or model downloads are required.'),
                   self.saved_row, box(label('This device'), self.name),
                   label('Pair with a server', 'section'),
                   label('Find a server on your LAN or enter its address. Compare fingerprints before entering the PIN.'),
                   box(button('_Discover via mDNS', self.discover), self.found),
                   box(label('IPv4'), self.ip, label('Port'), self.port,
                       button('_Check fingerprint', self.identify)), Gtk.Separator(),
                   label('Or use a QR code directly from a trusted server.'),
                   box(self.qr_text, button('_Use QR text', self.parse), button('Scan _PNG…', self.scan)),
                   self.verify, vertical=True)

    def saved(self, info):
        self.saved_row.set_visible(bool(info))
        self.saved_name.set_text(description(info) if info else '')

    def check_server(self):
        self.call('Checking server identity and GPU…',self.c.check,self.notice.set_text)

    def launch_remote(self):
        self.launch('remote',self.c.remote)

    def forget(self):
        if self.confirm('Forget this server?', self.saved_name.get_text(), 'Forget'):
            self.call('Removing saved connection…', self.c.forget, lambda _: self.saved(None))

    def discover(self):
        self.reset_identity()
        self.found.remove_all()
        self.found.hide()

        def discovered(results):
            self.results = results
            if not results:
                self.notice.set_text('No servers found. Enter the server IPv4 address and port.')
                return
            for info in results:
                self.found.append_text(description(info))
            self.found.show()
            self.found.set_active(0)
        self.call('Finding servers…', self.c.discover, discovered)

    def select_server(self, combo):
        index = combo.get_active()
        if index >= 0:
            info = self.results[index]
            self.ip.set_text(info['ip'])
            self.port.set_text(str(info['port']))
            self.identify()

    def reset_identity(self, *_):
        self.target = None
        self.verify.hide()
        self.match.set_active(False)
        self.code.set_text('')

    def identify(self):
        self.reset_identity()
        self.qr_text.set_text('')
        try:
            ip = str(IPv4Address(self.ip.get_text().strip()))
            port = int(self.port.get_text())
            if not 1024 <= port <= 65535:
                raise ValueError
        except ValueError:
            self.notice.set_text('Enter the server IPv4 address and port 1024–65535.')
            return
        self.call('Reading fingerprint…', lambda: self.c.identify(ip, port), self.show_identity)

    def scan(self):
        path = self.choose()
        if path:
            self.parse(path)

    def parse(self, path=None):
        self.reset_identity()
        uri = self.qr_text.get_text().strip()
        self.call('Reading QR code…', lambda: self.c.parse(self.c.scan(path) if path else uri),
                  lambda info: self.show_identity(info, qr=True))

    def show_identity(self, info, qr=False):
        self.ip.set_text(info['ip'])
        self.port.set_text(str(info['port']))
        self.qr_text.set_text('')
        self.target = info
        self.trusted_qr = qr
        self.identity.set_text(description(info) + '\nFingerprint: ' + info['fingerprint'])
        self.match.set_visible(not qr)
        self.code.set_visible(not qr)
        self.verify.show()
        self.can_pair()
        (self.pair_btn if qr else self.match).grab_focus()

    def can_pair(self, *_):
        ready = self.target and self.name.get_text().strip() and (self.trusted_qr or
                (self.match.get_active() and self.code.get_text().strip()))
        self.pair_btn.set_sensitive(bool(ready))

    def pair(self):
        info = self.target
        if not info or not (self.trusted_qr or self.match.get_active()):
            return
        code = info['code'] if self.trusted_qr else self.code.get_text().strip()
        name = self.name.get_text().strip()
        if not code or not name:
            return

        def paired(_):
            self.reset_identity()
            self.saved(info)
            self.notice.set_text('Paired. Launch the saved remote to connect.')
        self.call('Pairing device…', lambda: self.c.pair(info['ip'], info['port'],
                  info['fingerprint'], code, name), paired)


def run(controller, client_only=False):
    if not Gtk.init_check()[0]:
        raise RuntimeError('RF Connect needs a graphical display.')
    panel = Panel(controller, client_only)
    if os.getenv('RF_PREVIEW_MODE')=='remote' and os.getenv('RF_CONNECT_PREVIEW'):
        def remote_preview():
            if panel.busy:return True
            panel.pages.set_visible_child_name('remote')
            return False
        GLib.timeout_add(50,remote_preview)
    if os.getenv('RF_PREVIEW') and os.getenv('RF_TEST_WORKSPACE') and not client_only:
        def test_launch():
            if panel.busy:return True
            panel.launch_local()
            return False
        GLib.timeout_add(50,test_launch)
    dest = os.getenv('RF_CONNECT_PREVIEW')
    if dest:
        from gi.repository import Gdk
        def capture():
            w=panel.window.get_window()
            from PIL import Image
            pix=Gdk.pixbuf_get_from_window(w,0,0,w.get_width(),w.get_height())
            mode='RGBA' if pix.get_has_alpha() else 'RGB'
            Image.frombytes(mode,(w.get_width(),w.get_height()),pix.get_pixels(),
                            'raw',mode,pix.get_rowstride()).save(dest,'PNG')
            panel.window.destroy()
            return False
        GLib.timeout_add(650,capture)
    Gtk.main()
