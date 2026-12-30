"""Workstation application. Uses the installed per-user inference service."""
import json, sys, threading, subprocess, time, re
from pathlib import Path
from collections import deque
import gi
gi.require_version('Gtk','3.0')
gi.require_foreign('cairo')
from gi.repository import Gtk as G, Gdk, GLib, GdkPixbuf
import auto_resources as auto
from desktop_picker import installed, FILES
from desktop_policy import capacity

HERE=Path(__file__).resolve().parent
ART=HERE.parent/'studio'
sys.path.append(str(Path.home()/'.local/share/rf-launcher'))
import foundry as f
import monitor

def style(w,n):
    for c in n.split():w.get_style_context().add_class(c)
    return w

def label(t='',cls=''):
    return style(G.Label(label=t,xalign=0),cls)

def box(*items,v=False,gap=12,cls=''):
    b=style(G.Box(orientation=G.Orientation.VERTICAL if v else G.Orientation.HORIZONTAL,spacing=gap),cls)
    for item in items:
        if item is None:item=G.Box();item.set_hexpand(not v);item.set_vexpand(v)
        b.add(item)
    return b

def btn(name,action,cls=''):
    b=style(G.Button(label=name),cls);b.connect('clicked',lambda _:action());return b

def image(name,size):
    return G.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_scale(str(ART/name),size,-1,True))

def scroll(w):
    s=G.ScrolledWindow();s.set_policy(G.PolicyType.NEVER,G.PolicyType.AUTOMATIC);s.add(w);s.set_vexpand(True);return s

def editor(edit=False):
    t=G.TextView(editable=edit,wrap_mode=G.WrapMode.WORD_CHAR,left_margin=16,right_margin=16,top_margin=14,bottom_margin=14,pixels_below_lines=4)
    t.set_cursor_visible(edit);return t

def call(path,data=None):
    with f.connect(f.PORT,'POST' if data else 'GET',path,json.dumps(data) if data else None,
                   {'Authorization':'Bearer '+f.KEY,'Content-Type':'application/json'},590 if data else 3) as r:
        if r.status!=200:raise RuntimeError(json.load(r)['error']['message'])
        if not data or not data.get('stream'):
            yield json.load(r);return
        for line in r:
            if not line.startswith(b'data:'):continue
            payload=line[5:].strip()
            if payload==b'[DONE]':return
            if payload:yield json.loads(payload)

def api(path,data=None):return next(call(path,data))

def later(fn,*args):
    def run():fn(*args);return False
    GLib.idle_add(run)

def run(fn):threading.Thread(target=fn,daemon=True).start()
def open_url(url):subprocess.Popen(['xdg-open',str(url)])
def sharing():return subprocess.run(['systemctl','--user','is-active','--quiet','rf-laptop']).returncode==0

class Studio:
    def __init__(self,preview=False):
        self.w=G.OffscreenWindow() if preview else G.Window(title='Radeon Foundry · Control Center')
        self.w.set_name('studio');self.w.set_default_size(1150,765);self.w.set_icon_from_file(str(ART/'mark.svg'))
        css=G.CssProvider();css.load_from_path(str(ART/'style.css'))
        G.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(),css,800)
        self.hw=monitor.Hardware();self.history=deque(maxlen=90);self.busy=False;self.refreshing=False
        self.keys=list(f.MODELS);self.data=api('/monitor');self.active=self.data['active'];self.lan=sharing()
        self.sessions={};self.saved=[];self.cancel=threading.Event();self.nav={};self.actions=[]
        self.stack=G.Stack();self.stack.set_homogeneous(False);self.stack.set_hexpand(True);self.stack.set_vexpand(True)
        self.heading=label('','title');self.state=label('','muted');self.note=label('Ready','muted');self.note.set_line_wrap(True);self.note.set_max_width_chars(67)
        self.device=label('','muted');self.connection=label('','red');self.model=label('','bold')
        self.w.set_default_size(1340,840)
        if preview:self.w.set_size_request(1340,840)
        rail=box(box(image('mark.svg',34),box(label('Radeon Foundry','brand'),label('Control Center   /   0.4','muted'),v=True,gap=0)),v=True,cls='rail',gap=6)
        rail.set_size_request(224,-1)
        new=btn('＋   New chat',lambda:(self.clear(),self.goto('Chat' if self.active else 'Models')),'primary');new.set_margin_top(18);new.set_margin_bottom(14);rail.add(new);self.actions.append(new)
        for title,icon,page in [('Overview','view-grid',self.dashboard),('Models','drive-harddisk',self.library),('Chat','mail-message-new',self.chat),('Performance','utilities-system-monitor',self.performance),('Activity','document-open-recent',self.activity),('Connections','network-wired',self.connections),('Settings','preferences-system',self.settings)]:
            b=style(G.Button(),'nav');b.add(box(G.Image.new_from_icon_name(icon+'-symbolic',G.IconSize.MENU),label(title)))
            b.connect('clicked',lambda _,t=title:self.goto(t));rail.add(b);self.nav[title]=b
            self.stack.add_named(page(),title)
        self.recent=box(v=True,gap=4);recent=label('Recent chats','muted');recent.set_margin_top(18);rail.add(recent);rail.add(scroll(self.recent))
        self.vram=G.ProgressBar();rail.pack_end(box(self.connection,label('RX 9070 XT','bold'),self.vram,self.device,v=True,gap=8,cls='hardware'),False,False,0)
        self.unload=btn('Unload',lambda:self.load(None));self.actions.append(self.unload)
        collapse=btn('☰',lambda:rail.set_visible(not rail.get_visible()),'flat');collapse.set_tooltip_text('Toggle navigation')
        content=box(box(collapse,self.heading,None,self.state,self.unload),self.stack,box(self.note,None,btn('Terminal monitor',lambda:subprocess.Popen(['x-terminal-emulator','-e',str(Path.home()/'.local/bin/rf-monitor')]),'flat'),btn('Open WebUI  ↗',lambda:open_url(f.UI),'flat'),cls='foot'),v=True,gap=15)
        content.set_border_width(22);self.w.add(box(rail,content,gap=0))
        self.select(self.active or self.keys[0]);self.goto('Overview');self.update(self.data,self.lan);self.restore()
        self.w.connect('key-press-event',self.shortcut)
        self.w.show_all();self.w.connect('destroy',lambda _:G.main_quit() if G.main_level() else None)
        if not preview:GLib.timeout_add(1000,self.refresh)

    def goto(self,name):
        for k,b in self.nav.items():
            c=b.get_style_context();(c.add_class if k==name else c.remove_class)('selected')
        self.stack.set_visible_child_name(name);self.heading.set_text(name)
        if name=='Chat':self.input.grab_focus()

    def shortcut(self,_,e):
        if e.state&Gdk.ModifierType.CONTROL_MASK:
            if Gdk.KEY_1<=e.keyval<=Gdk.KEY_7:
                self.goto(list(self.nav)[e.keyval-Gdk.KEY_1]);return True
            if e.keyval==Gdk.KEY_n and not self.busy:self.clear();self.goto('Chat');return True
        if e.keyval==Gdk.KEY_Escape and self.stop.get_sensitive():self.cancel.set();return True
        return False

    def dashboard(self):
        self.desc=label('','muted');self.launch=btn('Choose a model',lambda:self.goto('Models'),'primary')
        hero=box(box(label('Local inference','red'),self.model,self.desc,box(self.launch,btn('Open chat',lambda:self.goto('Chat'))),v=True,gap=14),None,image('card.svg',222),cls='panel hero')
        self.model.get_style_context().add_class('title')
        self.metrics=[];stats=box();stats.set_homogeneous(True)
        for title in ['GPU memory','System RAM','GPU load','Board power']:
            value=label('—','big');bar=G.ProgressBar();self.metrics.append((value,bar))
            stats.add(box(label(title,'muted'),value,bar,v=True,cls='metric'))
        self.chart=G.DrawingArea();self.chart.set_size_request(-1,96);self.chart.connect('draw',self.draw)
        self.last=label('','bold');self.chart.set_vexpand(True)
        self.sensors=label('','muted')
        return scroll(box(hero,style(stats,'panel'),box(box(label('GPU activity','bold'),None,label('Last 90 seconds   /   0–100%','muted')),self.chart,self.sensors,self.last,v=True,cls='panel'),v=True,gap=16))

    def draw(self,w,c):
        width,height=w.get_allocated_width(),w.get_allocated_height();c.set_line_width(1)
        for n in range(5):
            c.set_source_rgb(.22,.22,.26);c.move_to(0,n*height/4);c.line_to(width,n*height/4);c.stroke()
        for i,val in enumerate(self.history):
            x=width*(90-len(self.history)+i)/89;y=(height-4)*(1-val/100)+2
            if i==0:c.move_to(x,y)
            c.line_to(x,y)
        c.set_source_rgb(1,.15,.3);c.set_line_width(2);c.stroke_preserve()
        c.line_to(width,height);c.line_to(width*(90-len(self.history))/89,height);c.close_path();c.set_source_rgba(1,.12,.28,.12);c.fill()

    def library(self):
        self.picks={};left=box(label('Model library   /   7','muted'),v=True,gap=7)
        for k,(name,m,_,_) in f.MODELS.items():
            b=style(G.Button(),'modelrow');b.connect('clicked',lambda _,key=k:self.select(key));b.add(box(label(name,'bold'),label(f.MODELS[k][3],'muted'),v=True,gap=3));self.picks[k]=b;left.add(b)
        self.spec=label('','big');self.engine=label('','muted');self.budget=label();self.budget.set_line_wrap(True);self.budget.set_max_width_chars(48)
        self.windows={k:btn(f'{k}K',lambda n=k:self.set_window(n)) for k in (32,64,128,256)}
        self.loadbtn=btn('Load selected model',lambda:self.load(self.selected),'primary');self.actions.append(self.loadbtn)
        self.memory=[];meters=box(v=True,gap=10)
        for title in ('Free VRAM','Available RAM'):
            n=label('','bold');p=G.ProgressBar();self.memory.append((n,p));meters.add(box(label(title,'muted'),None,n));meters.add(p)
        right=box(self.spec,self.engine,label('Context window','bold'),box(*self.windows.values()),label('Automatic settings','red'),self.budget,meters,None,self.loadbtn,btn('Open model folder',self.folder),v=True,cls='panel',gap=16);right.set_hexpand(True)
        return scroll(box(left,right,gap=18))

    def folder(self):open_url(Path.home()/'Models'/FILES[f.MODELS[self.selected][1]][0].split('/')[0])

    def select(self,key):
        self.selected=key;name,m,_,spec=f.MODELS[key];self.spec.set_text(name);self.engine.set_text(spec)
        for k,b in self.picks.items():
            c=b.get_style_context();(c.add_class if k==key else c.remove_class)('selected')
        self.set_window(round(self.data['contexts'][key]/1024))

    def set_window(self,k):
        self.window=k
        for n,b in self.windows.items():
            c=b.get_style_context();(c.add_class if n==k else c.remove_class)('selected')
        self.plan()

    def plan(self):
        m=f.MODELS[self.selected][1];ctx=capacity(m,self.window);ok=installed(m)
        try:
            resources=auto.snapshot()
            if self.active:detail='Memory checked again when switching models.'
            else:detail=auto.choose(m,ctx,resources,f.TABLE)['label']
        except (ValueError,OSError) as exc:detail=str(exc);ok=False
        self.budget.set_text(f'{ctx:,} usable tokens   ·   {auto.RAM[m]+2} GiB RAM budget\n\n'+(detail if installed(m) else 'Missing files in ~/Models'))
        self.loadbtn.set_sensitive(ok and not self.busy)

    def job(self,notice,work):
        if self.busy:return
        self.busy=True;self.note.set_text(notice)
        for b in self.actions:b.set_sensitive(False)
        def done(text):
            self.busy=False;self.note.set_text(text[:200]);self.stop.set_sensitive(False)
            for b in self.actions:b.set_sensitive(True)
            self.refresh()
        def worker():
            try:result=work()
            except Exception as exc:result=str(exc)
            later(done,result)
        run(worker)

    def load(self,key):
        k=self.window
        def work():
            if not key:api('/stop',{'model':''});return 'Model unloaded.'
            api('/load',{'model':key,'window':k})
            subprocess.run([sys.executable,'-B',f.HERE/'sync-context.py'],check=True,stdout=subprocess.DEVNULL)
            return f'{f.MODELS[key][0]} loaded at {k}K.'
        self.job('Applying automatic settings…' if key else 'Unloading…',work)

    def chat(self):
        self.chatname=label('','bold');self.transcript=style(editor(),'conversation');self.input=style(editor(True),'composer')
        self.input.get_accessible().set_name('Message the active model');self.transcript.get_accessible().set_name('Conversation')
        self.out=scroll(self.transcript);self.input.connect('key-press-event',self.keypress)
        self.sendbtn=btn('Send',self.send,'primary pill');self.stop=btn('Stop',self.cancel.set,'pill');self.stop.set_sensitive(False)
        self.actions.append(self.sendbtn)
        self.live=label('','muted')
        compose=scroll(self.input);compose.set_vexpand(False);compose.set_size_request(-1,88)
        attach=btn('＋ File',self.attach_text,'flat');attach.set_tooltip_text('Insert a local text file into your draft')
        center=box(self.out,self.live,box(compose,box(attach,None,self.stop,self.sendbtn),v=True,cls='inputarea',gap=4),v=True)
        self.source=style(editor(),'source');self.source.set_wrap_mode(G.WrapMode.NONE)
        self.files=G.ComboBoxText();self.files.connect('changed',self.pick_file);self.blocks=[]
        source=scroll(self.source);source.set_policy(G.PolicyType.AUTOMATIC,G.PolicyType.AUTOMATIC)
        self.copy=btn('Copy',self.copy_file);self.save=btn('Save as…',self.save_file)
        self.pane=box(box(label('Source','bold'),None,self.copy,self.save),self.files,source,v=True,cls='sourcepane')
        split=G.Paned.new(G.Orientation.HORIZONTAL);split.pack1(center,True,False);split.pack2(self.pane,True,False);split.set_position(495);split.set_wide_handle(True);self.pane.set_margin_start(12)
        self.context=label('','muted');self.input.set_tooltip_text('Enter to send · Shift + Enter for a new line')
        self.transcript.get_buffer().create_tag('speaker',foreground='#ff6379',weight=700,pixels_below_lines=7,pixels_above_lines=10)
        self.transcript.get_buffer().create_tag('snippet',foreground='#ff91a4',weight=600)
        self.source.get_buffer().create_tag('keyword',foreground='#ff7792',weight=700)
        self.source.get_buffer().create_tag('literal',foreground='#9cdac5')
        return box(box(self.chatname,self.context,None,btn('Switch model',lambda:self.goto('Models'),'flat'),btn('Code pane',lambda:self.pane.set_visible(not self.pane.get_visible()))),split,v=True)

    def attach_text(self):
        d=G.FileChooserDialog(title='Insert a text file',transient_for=self.w,action=G.FileChooserAction.OPEN)
        d.add_buttons('Cancel',G.ResponseType.CANCEL,'Insert text',G.ResponseType.OK)
        try:
            if d.run()!=G.ResponseType.OK:return
            path=Path(d.get_filename())
            if not path.is_file() or path.stat().st_size>65536:raise ValueError('Choose a text file up to 64 KiB.')
            text=path.read_text(encoding='utf8')
            if '\0' in text:raise ValueError('Choose a plain text file.')
            self.input.get_buffer().insert_at_cursor(f'\n{path.name}:\n```\n{text}\n```\n');self.input.grab_focus()
        except (ValueError,OSError) as exc:self.note.set_text(str(exc)[:120])
        finally:d.destroy()

    def artifacts(self,answer):
        self.blocks=re.findall(r'```([\w.+#-]*)[^\n]*\n(.*?)```',answer,re.S)
        self.files.remove_all()
        for n,(lang,code) in enumerate(self.blocks,1):self.files.append_text(f'{lang or "text"}    /    Block {n}    ·    {len(code.splitlines())} lines')
        self.files.set_active(0);self.pick_file(self.files)

    def pick_file(self,combo):
        n=combo.get_active();valid=0<=n<len(self.blocks)
        for b in (self.copy,self.save):b.set_sensitive(valid)
        buf=self.source.get_buffer();text=self.blocks[n][1] if valid else 'Code blocks from a reply will appear here.'
        buf.set_text(text)
        if valid:
            for token in re.finditer(r'''(\b(?:from|import|def|class|while|in|for|if|else|elif|return|assert|let|const|function|async|await|try|except|with|as)\b)|#[^\n]*|"[^"\n]*"|'[^'\n]*'|\b\d+\b''',text):
                buf.apply_tag_by_name('keyword' if token[1] else 'literal',buf.get_iter_at_offset(token.start()),buf.get_iter_at_offset(token.end()))

    def copy_file(self):
        G.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(self.blocks[self.files.get_active()][1],-1)
        self.note.set_text('Copied code to the clipboard.')

    def save_file(self):
        lang,text=self.blocks[self.files.get_active()]
        d=G.FileChooserDialog(title='Save source',transient_for=self.w,action=G.FileChooserAction.SAVE)
        d.add_buttons('Cancel',G.ResponseType.CANCEL,'Save',G.ResponseType.OK);d.set_do_overwrite_confirmation(True)
        d.set_current_name('answer.'+{'python':'py','javascript':'js','html':'html','rust':'rs','css':'css','json':'json'}.get(lang,'txt'))
        try:
            if d.run()==G.ResponseType.OK:
                Path(d.get_filename()).write_text(text);self.note.set_text('Saved source file.')
        except OSError as exc:self.note.set_text(str(exc))
        finally:d.destroy()

    def restore(self):
        history=self.sessions.get(self.active,[])
        buf=self.transcript.get_buffer();buf.set_text('')
        if not history:buf.set_text('Ask a question or request code below.' if self.active else 'Choose a model in Models to start chatting.')
        for x in history:
            user=x['role']=='user';name='You' if user else f.MODELS[self.active][0]
            buf.insert_with_tags_by_name(buf.get_end_iter(),name+'\n','speaker')
            text=x['content']
            if not user:
                text=re.sub(r'```([\w.+#-]*)[^\n]*\n(.*?)```',lambda m:f'›  {m[1] or "Text"}   ·   {len(m[2].splitlines())} lines in Source',text,flags=re.S)
            for line in text.strip().splitlines():
                if not user and line.startswith(('#','›')):buf.insert_with_tags_by_name(buf.get_end_iter(),line.lstrip('# ')+'\n','snippet')
                else:buf.insert(buf.get_end_iter(),line+'\n')
        self.artifacts('\n'.join(x['content'] for x in history if x['role']=='assistant'))
        for b in self.recent.get_children():self.recent.remove(b)
        if not self.saved:self.recent.add(label('No earlier chats','muted'))
        if not self.saved:self.recent.add(label('No earlier chats','muted'))
        for key,chat in self.saved:
            b=btn(chat[0]['content'].strip().splitlines()[0][:16],lambda k=key,h=chat:self.resume(k,h))
            b.set_tooltip_text(f.MODELS[key][0]);self.recent.add(b)
        self.recent.show_all()

    def resume(self,key,chat):
        if self.busy:return
        if key!=self.active:
            self.select(key);self.goto('Models');self.note.set_text('Load this model first, then reopen the chat.');return
        self.saved=[(k,h) for k,h in self.saved if h is not chat];self.clear();self.sessions[key]=chat;self.restore();self.goto('Chat')

    def keypress(self,_,e):
        if e.keyval==Gdk.KEY_Return and not e.state&Gdk.ModifierType.SHIFT_MASK:self.send();return True
        return False

    def clear(self):
        old=self.sessions.pop(self.active,None)
        if old:self.saved=([(self.active,old)]+self.saved)[:20]
        self.restore()

    def append(self,t):
        buf=self.transcript.get_buffer();buf.insert(buf.get_end_iter(),t)
        self.transcript.scroll_to_iter(buf.get_end_iter(),0,False,0,0)

    def send(self):
        if self.busy:return
        if not self.active:self.goto('Models');return
        buf=self.input.get_buffer();prompt=buf.get_text(*buf.get_bounds(),True).strip()
        if not prompt:return
        buf.set_text('');key=self.active;history=self.sessions.setdefault(key,[]);self.cancel.clear();self.stop.set_sensitive(True)
        if not history:self.transcript.get_buffer().set_text('')
        question=dict(role='user',content=prompt);self.append('You\n'+prompt+'\n\n'+f.MODELS[key][0]+'\n')
        payload=dict(model=key,messages=history+[question],temperature=self.temp.get_value(),max_tokens=self.limit.get_value_as_int(),stream=True)
        def work():
            answer=[];thinking=False
            for event in call('/v1/chat/completions',payload):
                if self.cancel.is_set():later(self.append,'\n[Stopped]\n\n');return 'Stream stopped.'
                if event.get('error'):raise RuntimeError('Engine reported an error')
                delta=(event.get('choices') or [{}])[0].get('delta',{})
                text=delta.get('content');reason=delta.get('reasoning_content') or delta.get('reasoning')
                if reason:later(self.append,reason);thinking=True
                if text:
                    later(self.append,('\n\n' if thinking else '')+text);answer.append(text);thinking=False
            later(self.append,'\n\n')
            if not answer:return 'No final text. Try a larger response limit.'
            history.extend([question,dict(role='assistant',content=''.join(answer))]);later(self.restore);return 'Response complete.'
        self.job('Generating…',work)

    def performance(self):
        self.readings=label('','mono');self.speedtest=label('','bold')
        test=btn('Run 256-token test',self.benchmark,'primary');self.actions.append(test)
        return scroll(box(box(label('Live hardware','big'),self.readings,v=True,cls='panel'),box(label('Inference check','big'),label('One request on the active engine. Includes reasoning tokens.','muted'),test,self.speedtest,v=True,cls='panel'),v=True))

    def benchmark(self):
        if not self.active:self.goto('Models');return
        key=self.active
        def work():
            start=time.monotonic();obj=api('/v1/chat/completions',dict(model=key,temperature=0,max_tokens=256,messages=[dict(role='user',content='Explain the solar system planet by planet in detail.')]))
            elapsed=time.monotonic()-start;n=(obj.get('usage') or {}).get('completion_tokens')
            later(self.speedtest.set_text,f'{key}   ·   {n} tokens   ·   {n/elapsed:.2f} tok/s end-to-end' if n else f'Elapsed {elapsed:.2f}s · no token count reported')
            return 'Inference check complete.'
        self.job('Measuring inference…',work)

    def activity(self):
        self.logs=label('','mono');self.logs.set_selectable(True);self.logs.set_yalign(0)
        return scroll(box(label('Recent requests and engine events','big'),self.logs,v=True,cls='panel'))

    def connections(self):
        self.share=btn('',self.toggle,'primary');self.actions.append(self.share);self.id_label()
        url=label('https://192.168.10.9:11439/v1','bold');url.set_selectable(True)
        return scroll(box(box(label('Laptop access','big'),url,label('OpenAI-compatible HTTPS   ·   Active model only   ·   Local network','muted'),self.share,label('Transfer only desktop.crt and agent.key privately. Never share desktop.key.'),btn('Open connection guide',lambda:open_url(HERE.parent/'docs/CONTROL-CENTER.md')),btn('Open credentials folder',lambda:open_url(f.HERE.parent/'rf-laptop')),v=True,cls='panel'),box(label('Desktop API','big'),label('http://127.0.0.1:11438/v1'),self.api_id if hasattr(self,'api_id') else self.id_label(),v=True,cls='panel'),v=True))

    def id_label(self):
        self.api_id=label('','muted');self.api_id.set_selectable(True);return self.api_id

    def toggle(self):
        action='stop' if self.lan else 'start'
        def work():
            subprocess.run(['systemctl','--user',action,'rf-laptop'],check=True);return 'Laptop access updated.'
        self.job('Changing laptop access…',work)

    def settings(self):
        self.temp=G.SpinButton.new_with_range(0,1.5,.05);self.temp.set_digits(2);self.temp.set_value(.3)
        self.limit=G.SpinButton.new_with_range(128,8192,128);self.limit.set_value(2048)
        return scroll(box(box(label('Chat generation','big'),box(label('Temperature'),None,self.temp),box(label('Maximum response tokens'),None,self.limit),label('Session only. Chats stay in memory until you clear them or close this window.','muted'),v=True,cls='panel'),box(label('Automatic placement','big'),label('RX 9070 XT   ·   HIP   ·   One active model\n\n15,850 MiB board limit   ·   100 °C cutoff   ·   15 min idle unload\n\n32K minimum context   ·   2 GiB system reserve'),btn('Browse installed models',lambda:open_url(Path.home()/'Models')),v=True,cls='panel'),v=True))

    def refresh(self):
        if not self.refreshing:
            self.refreshing=True
            def worker():
                try:later(self.update,api('/monitor'),sharing())
                except Exception:later(self.offline)
            run(worker)
        return True

    def offline(self):
        self.refreshing=False;self.connection.set_text('Service offline');self.state.set_text('Reconnecting…')

    def update(self,data,lan):
        self.refreshing=False;self.data=data;self.lan=lan;key=data['active'];h=self.hw
        if key!=self.active and not self.busy:
            self.active=key;self.restore()
        current=data['current'];rows=data['rows'];last=current or (rows or [{}])[0]
        self.state.set_text(f"{current.get('state','Ready' if key else 'Idle')}    ·    {data['waiting']} queued")
        self.connection.set_text('●  LAN enabled' if lan else '●  Desktop only');self.share.set_label('Stop laptop access' if lan else 'Start laptop access')
        self.unload.set_sensitive(bool(key) and not self.busy);self.api_id.set_text('Model ID: '+(key or 'No active model'))
        self.model.set_text(f.MODELS[key][0] if key else 'No model loaded');self.chatname.set_text(self.model.get_text())
        self.context.set_text(f"{round(data['contexts'][key]/1024)}K context" if key else '')
        self.desc.set_text(f"{data['contexts'][key]:,} tokens   ·   {data['profile']}" if key else 'Choose a model to start a local session.')
        self.launch.set_label('Switch model' if key else 'Choose a model')
        self.last.set_text(f"{data['count']} requests   ·   {monitor.speed(last)}   ·   {last.get('output','—')} output tokens")
        self.logs.set_text('\n'.join(f"{r['clock']}   {r['model']:<21} {r['state']:<10} {monitor.speed(r)}" for r in rows)+'\n\n'+'\n'.join(data['events']))
        self.plan();h.update(last);self.history.append(h.load or 0);self.chart.queue_draw()
        self.device.set_text(f'{h.used/1024:.1f} / {h.cap/1024:.1f} GiB')
        self.vram.set_fraction(h.used/h.cap)
        self.sensors.set_text(f'GPU  {h.edge:.0f} °C      Hotspot  {h.hot:.0f} °C      Memory  {h.vtemp:.0f} °C      Fan  {monitor.fmt(h.fan," RPM")}')
        for (n,p),(used,total) in zip(self.memory,[(h.used/1024,h.cap/1024),(h.ram,h.total)]):
            n.set_text(f'{total-used:.1f} of {total:.1f} GiB');p.set_fraction(1-used/total)
        self.live.set_text(f"{'Live' if current else 'Last'}  {monitor.speed(last)}   ·   {monitor.fmt(h.load,'%')} GPU   ·   {h.used/1024:.1f} GiB VRAM   ·   {monitor.fmt(h.edge,' °C')}")
        for (value,bar),(number,maximum,unit) in zip(self.metrics,[(h.used/1024,h.cap/1024,' GiB'),(h.ram,h.total,' GiB'),(h.load,100,'%'),(h.power,h.limit,' W')]):
            value.set_text(monitor.fmt(number,unit,1 if unit==' GiB' else 0));bar.set_fraction(min(1,(number or 0)/(maximum or 1)))
        self.readings.set_text('\n\n'.join(f'{name:<20} {val:<18} {detail}' for name,val,detail,*_ in h.cards))

if __name__=='__main__':
    app=Studio('--preview' in sys.argv)
    if '--preview' in sys.argv:
        for title in app.nav:
            app.goto(title);app.w.resize(1150,765)
            for _ in range(12):
                while G.events_pending():G.main_iteration()
                time.sleep(.008)
            app.w.get_pixbuf().savev('/tmp/opencode/rf-'+title+'.png','png',[],[])
    else:G.main()
