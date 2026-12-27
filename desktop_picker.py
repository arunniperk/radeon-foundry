"""Native desktop selection; engine management stays in the local service."""
from pathlib import Path
import gi
gi.require_version('Gtk','3.0')
from gi.repository import Gtk, Gdk
from desktop_policy import capacity

FILES={
 'qwen4':('Qwen4-35B/STQ/Qwen4-35B-A3B-STQ-3.000bpw-16GB.basalt',),
 'inkling':('Inkling-2-Mini/Optimized/ie-fast.gguf','Inkling-2-Mini/Optimized/ie-dspark.gguf'),
 'gemma':('Gemma-4-26B/gemma-4-26B_q4_0-it.gguf',),
 'bolt':('Nemotron-3.5-Bolt/*REAP50*.gguf','Nemotron-3.5-Bolt/*LiLiCorr*.gguf'),
 'qwen38':('Qwen3.8-Flash-Next-122B/pack/experts.bin','Qwen3.8-Flash-Next-122B/pack/dense.bin','Qwen3.8-Flash-Next-122B/mtp/mtp-q2_0.gguf'),
 'glimmer':('Muse-Glimmer-1.5-30B/EXL3/models/*/*.safetensors','Muse-Glimmer-1.5-30B/EXL3/drafts/*/*.safetensors'),
 'compact':('Mistral-5-Nano-95B/EXL3/models/*/*.safetensors',)}

def installed(model):
    base=Path.home()/'Models'
    return all(any(p.is_file() and p.stat().st_size>0 for p in base.glob(pattern)) for pattern in FILES[model])

CSS=b'''
#foundry, #foundry list { background:#16171c; color:#f6f5f4; font: 11pt sans-serif; }
#foundry label {color:#f6f5f4;}
#foundry .title {font-size:17pt; font-weight:800;}
#foundry .info {color:#c3c6d1; font-size:10pt;}
#foundry row {padding:10px 15px; border-left:4px solid transparent;}
#foundry row:hover {background:#292a32;}
#foundry row:selected {background:#39232d; border-color:#ff365c;}
#foundry button {background:#30323c; color:white; border:1px solid #444752; box-shadow:none; text-shadow:none; padding:9px 12px; border-radius:6px;}
#foundry button:hover {background:#414452;}
#foundry button:checked {background:#562634; border-color:#ff5475;}
#foundry .start {background:#be1338; border-color:#f23054; font-weight:bold;}
#foundry .start:hover {background:#df2045;}
#foundry button:disabled {opacity:0.5;}
#foundry button:focus, #foundry row:focus {outline:2px solid #ffc0ca; outline-offset:-3px;}
'''

def choose(models,status,preview=None):
    if preview:Gtk.Settings.get_default().set_property('gtk-enable-animations',False)
    style=Gtk.CssProvider();style.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(),style,800)
    window=Gtk.OffscreenWindow() if preview else Gtk.Window(title='Radeon Foundry')
    window.set_name('foundry');window.set_border_width(24)
    window.set_position(Gtk.WindowPosition.CENTER)
    window.set_icon_from_file(str(Path.home()/'.local/share/rf-launcher/mark.svg'))
    def box(vertical=False,gap=12):return Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL,spacing=gap)
    def label(text,css=''):
        widget=Gtk.Label(label=text,xalign=0)
        if css:widget.get_style_context().add_class(css)
        return widget
    def button(text,fn):
        b=Gtk.Button(label=text);b.connect('clicked',fn);return b
    root=box(True,22);window.add(root)
    heading=box();root.add(heading)
    heading.pack_start(label('Radeon Foundry','title'),True,True,0)
    heading.add(label(f"RX 9070 XT    /    {status['usage']:,} MiB in use",'info'))
    main=box(False,26);root.add(main)
    listing=Gtk.ListBox();listing.set_selection_mode(Gtk.SelectionMode.SINGLE);main.add(listing)
    keys=list(models);available={k:installed(models[k][1]) for k in keys}
    for key in keys:
        row=box();row.pack_start(label(models[key][0]),True,True,0)
        row.add(label('Missing' if not available[key] else 'Loaded' if key==status['active'] else f"{round(status['contexts'][key]/1024)}K",'info'))
        listing.add(row)
    panel=box(True,15);main.add(panel)
    title=label('','title');detail=label('','info');panel.add(title);panel.add(detail)
    panel.add(label('Context window'));buttons=box(False,7);panel.add(buttons)
    tokens=label('','info');panel.add(tokens)
    panel.pack_start(label('The monitor opens with the model.\nChat continues in Open WebUI.','info'),True,True,0)
    result=[];choices={};current=[None];updating=[False]
    def finish(key,k=None):
        result.extend([key,k]);window.destroy()
    def select(k):
        if updating[0]:return
        updating[0]=True
        current[0]=k
        for n,b in choices.items():b.set_active(n==k)
        updating[0]=False
        m=models[keys[listing.get_selected_row().get_index()]][1]
        tokens.set_text(f'{capacity(m,k):,} usable tokens')
    for k in (32,64,128,256):
        b=Gtk.ToggleButton(label=f'{k}K');choices[k]=b;buttons.add(b)
        b.connect('clicked',lambda _,n=k:select(n) if current[0]!=n or not _.get_active() else None)
    start=button('Load model and open chat',lambda _:finish(keys[listing.get_selected_row().get_index()],current[0]))
    start.get_style_context().add_class('start');panel.add(start)
    def show(_,row):
        if row is None:return
        key=keys[row.get_index()];title.set_text(models[key][0]);detail.set_text(models[key][3] if available[key] else 'Check files in ~/Models')
        start.set_sensitive(available[key]);select(round(status['contexts'][key]/1024))
    listing.connect('row-selected',show)
    foot=box();root.add(foot)
    foot.pack_start(label('One model at a time  ·  Local only','info'),True,True,0)
    unload=button('Unload',lambda _:finish('Unload'));unload.set_sensitive(bool(status['active']));foot.add(unload)
    foot.add(button('Open WebUI',lambda _:finish('Open WebUI')))
    listing.select_row(listing.get_row_at_index(keys.index(status['active']) if status['active'] in keys else 0))
    window.connect('key-press-event',lambda _,e: window.destroy() if e.keyval==Gdk.KEY_Escape else False)
    window.show_all()
    if preview:
        assert all(available.values()),available
        for i in reversed(range(len(keys))):
            listing.select_row(listing.get_row_at_index(i))
            for k,b in choices.items():
                b.clicked();assert current[0]==k and sum(w.get_active() for w in choices.values())==1
        choices[32].clicked()
        assert choices[32].get_active() and not choices[256].get_active()
        while Gtk.events_pending():Gtk.main_iteration()
        window.get_pixbuf().savev(str(preview),'png',[],[]);window.destroy();return
    window.connect('destroy',lambda _:Gtk.main_quit());Gtk.main()
    return tuple(result) if result else (None,None)
