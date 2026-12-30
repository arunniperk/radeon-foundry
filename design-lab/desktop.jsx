import React, { useEffect, useRef, useState } from "react";
import { Credits, engineName } from './branding.jsx';
import { Attachments, Editor, History, useChats } from './workspace.jsx';
import Insights from './insights.jsx';
import Downloads from './library.jsx';
import {
  Activity,
  ArrowUp,
  Check,
  Copy,
  Cpu,
  MessageSquare,
  Moon,
  Play,
  Plus,
  Power,
  Search,
  Square,
  Sun,
  Terminal,
  Zap,
} from "lucide-react";

const api = window.foundry;
const format = (n, unit = "", digits = 0) =>
  Number.isFinite(n) ? n.toFixed(digits) + unit : "—";
const gib = (n) => Number.isFinite(n) ? format(n / 1024, " GiB", 2) : '—';
const windows = ["32K", "64K", "128K", "256K"];

function LocalServer({copy, copied}) {
  const [info,setInfo] = useState(null), [pending,setPending] = useState(false),
    [confirm,setConfirm] = useState(false), [error,setError] = useState('');
  async function update(action) {
    setConfirm(false); setPending(true); setError('');
    try { setInfo(await api.server(action)); }
    catch { setError('Could not open LAN Access. Check the local service.'); }
    finally { setPending(false); }
  }
  useEffect(() => { update('status'); }, []);
  return <section className="section stack overflow-auto">
    <div className="between"><h2>Server</h2><button disabled={pending} onClick={()=>update('status')}>Refresh</button></div>
    {info && <>
      {info.connect && <div className="box p-4 stack"><strong>LAN Access</strong><p className="muted">Share this desktop, pair a device, or launch a remote Control Center.</p><button className="primary" disabled={pending} onClick={()=>update('connect')}>Server settings</button></div>}
      {['http://127.0.0.1:'+info.port+'/v1',...(info.connect?[]:['https://192.168.10.9:11439/v1'])].map((url,i)=><div className="box p-4 stack" key={url}>
        <strong>{i ? `LAN Access · ${info.enabled ? 'On' : 'Off'}` : 'This computer'}</strong>
        <div className="between flex-wrap"><code>{url}</code><button onClick={()=>copy(url)}>Copy URL</button></div>
        {i===1 && <><p className="muted">Private network · 192.168.10.0/24. Requires the laptop key and TLS certificate. Shares only the active model on port 11438.{info.port===11440 && ' Models loaded here on 11440 stay local.'}</p>
        <div className="row"><button disabled={pending} className="primary" onClick={()=>info.enabled ? update('stop') : confirm ? update('confirm-start') : setConfirm(true)}>{info.enabled ? 'Stop Local Server' : confirm ? 'Confirm LAN access' : 'Start Local Server'}</button>
        {confirm && <button onClick={()=>setConfirm(false)}>Cancel</button>}</div></>}
      </div>)}
    </>}
    {copied && <span className="green">Copied</span>}{error && <p className="red">{error}</p>}
  </section>;
}

function Finder({kind,items,close}) {
  const [query,search]=useState('');
  const [cursor,move]=useState(0);
  const active=useRef(null);
  const matches=items.filter(([title,detail])=>query.toLowerCase().trim().split(/\s+/).every(word=>(title+' '+detail).toLowerCase().includes(word)));
  const index=Math.min(cursor,matches.length-1);
  useEffect(()=>{active.current?.scrollIntoView({block:'nearest'});},[index,query]);
  function choose(item){if(item){close();item[2]();}}
  function key(e){
    if(e.nativeEvent.isComposing)return;
    if(e.key==='Escape')close();
    else if(e.key==='Enter')choose(matches[index]);
    else if(['ArrowDown','ArrowUp'].includes(e.key)&&matches.length)move((index+matches.length+(e.key==='ArrowDown'?1:-1))%matches.length);
    else return;
    e.preventDefault();
  }
  return <section className="stack p-5 min-h-0" onKeyDown={e=>{if(e.key==='Escape')close();}}>
    <div className="between"><strong>{kind==='models'?'Switch model':'Quick find'}</strong><button onClick={close}>Close · Esc</button></div>
    <input autoFocus className="rounded py-3" aria-label="Quick find" placeholder={kind==='models'?'Search local models':'Search models, pages or context sizes'} value={query} onKeyDown={key} onChange={e=>{search(e.target.value);move(0);}}/>
    <small>↑ ↓ Navigate · Enter Select · Ctrl+L Models · Ctrl+K All</small>
    <small>Choosing a model keeps your drafts and leaves GPU memory unchanged.</small>
    <div className="overflow-auto min-h-0">{matches.map((item,i)=><button key={item[0]} ref={index===i?active:null} className={'jump '+(index===i?'selected':'')} onClick={()=>choose(item)}>
      <strong>{item[0]}</strong><small>{item[1]}</small></button>)}{!matches.length && <p>No matching results.</p>}</div>
  </section>;
}

export default function Desktop({ Markdown, Tabs, Range }) {
  const [finder,find]=useState('');
  const [data, setData] = useState({}),
    [offline, setOffline] = useState("Connecting…"),
    [error, setError] = useState("");

  const [standard,setStandard] = useState({});
  const [id, select] = useState(""),
    [sizes, setSizes] = useState({});
  const store = useChats(id);
  const {chat, update} = store;
  const prompt = useRef(null), picker = useRef(null);
  const [busy, setBusy] = useState(""),
    [customTemp, setTemp] = useState(null),
    [topP, setTopP] = useState(null),
    [limit, setLimit] = useState(2048),
    [instructions, setInstructions] = useState(''),
    [light, theme] = useState(false),
    [tab, setTab] = useState(null);
  const [downloads, setDownloads] = useState(null),
    [pending, setPending] = useState(''),
    [failure, setFailure] = useState('');
  const [disconnected, setDisconnected] = useState(false);
  const lastTarget = useRef('');
  const log = tab === 'Activity';
  useEffect(() => {
    if (!api.downloads || pending) return;
    let stopped = false, timeout;
    async function poll() {
      let delay = 1500;
      try {
        const state = await api.downloads();
        if (stopped || state === null) return;
        setDownloads(state);
        setDisconnected(false);
        if (state.busy || state.error || (lastTarget.current === 'updates' && state.updates?.checking) ||
            (lastTarget.current === 'engines' && state.engines.every(e => e.ready))) setFailure('');
        const setup = state.busy || state.error || !state.models.some(m => m.ready);
        setTab(old => old ?? (setup ? 'Downloads' : 'Chat'));
        if (!state.busy && !state.updates?.checking) delay = 5000;
      } catch {
        if (!stopped) setDisconnected(true);
      }
      if (!stopped) timeout = setTimeout(poll, delay);
    }
    poll();
    return () => { stopped = true; clearTimeout(timeout); };
  }, [pending]);
  async function startDownload(target, selectedProfile) {
    if (pending || downloads.busy) return;
    lastTarget.current = target;
    setPending(target);
    setFailure('');
    try {
      const state = await api.downloads(target, selectedProfile);
      setDownloads(state);
      if (selectedProfile && !state.error) {
        setSizes(old => ({ ...old, [target]: undefined }));
        setStandard(old => ({ ...old, [target]: undefined }));
        await refresh();
      }
    } catch {
      setFailure(target === 'updates' ? 'Could not confirm the update check.' :
        selectedProfile ? 'Could not confirm the profile. Check the saved selection before retrying.' :
        'Could not confirm the download. Check progress before retrying.');
    } finally {
      setPending('');
    }
  }
  const [copied, notify] = useState(false),
    [samples, setSamples] = useState([]);
  const stream = useRef(null),
    frame = useRef(null),
    end = useRef(null),
    follow = useRef(true),
    timer = useRef(null);
  const { models = [], monitor: m = {}, gpu: g = {} } = data;
  const core = offline ? null : data.core;
  const chosen = models.find((x) => x.id === id),
    active = models.find((x) => x.id === m.active);
  const {rows, input, files} = chat;
  const entry = downloads?.models.find(model => model.id === id);
  const saved = entry?.profiles?.find(p => p.id === entry.profile);
  const windowK = (id === m.active && core?.window) || Math.round(m.contexts?.[id] / 1024),
    size = sizes[id] || ((id !== m.active && saved?.window) || windowK || 32) + "K";
  const codingLimit = core && size==='32K' && m.coding_limits?.[id];
  const codeLabel = id==='qwen4-35b' ? 'Direct code' : 'Rapid code';
  const coding = m.active===id ? ['RF HIP Direct','RF HIP Rapid'].includes(core?.route) : codingLimit && !standard[id];
  const fallback = !m.active && coding && g.vram_mib > codingLimit;
  const useSaved = saved && !sizes[id] && standard[id] === undefined;
  const profile = useSaved && id !== m.active ? saved.name : fallback ? 'Standard (VRAM fallback)' : coding ? codeLabel : 'Standard';
  const temp = customTemp ?? (coding && !fallback ? 0 : 0.2);
  const missing = entry && !entry.ready;
  const ready = !!chosen && !offline && !busy && !missing && pending !== id,
    loaded = id === m.active && windowK === parseInt(size),
    needsUnload = !!m.active && !loaded;
  const rates = m.rows || [],
    recent = rates.find((x) => x.model === id && x.rate);
  function pick(model){select(model);setTab('Chat');setError('');follow.current=true;find('');}
  function newChat() {
    if (busy || !id) return;
    store.create();
    pick(id);
    requestAnimationFrame(() => prompt.current?.focus());
  }
  function toggleHistory() {find(''); setTab(tab === 'History' && !finder ? 'Chat' : 'History');}
  function toggleEditor() {update({split:!chat.split});}
  function append() {
    update({input:input ? `${input}\n\n${chat.editor}` : chat.editor});
    requestAnimationFrame(() => {
      const el = prompt.current;
      el?.focus();
      el?.setSelectionRange(el.value.length, el.value.length);
    });
  }
  useEffect(() => {
    function shortcut(e) {
      if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || e.isComposing) return;
      const actions = {l:() => find('models'), k:() => find('all'), h:toggleHistory, n:newChat,
        o:() => picker.current?.click(), e:() => {if (prompt.current && id) toggleEditor();}};
      const run = Object.hasOwn(actions,e.key.toLowerCase()) && actions[e.key.toLowerCase()];
      if (!run) return;
      e.preventDefault();
      if (!e.repeat) run();
    }
    window.addEventListener('keydown', shortcut);
    return () => window.removeEventListener('keydown', shortcut);
  }, [id, busy, tab, finder, chat.split, chat.key]);
  const jumps=finder&&!busy ? models.map(x=>{
    const state=x.id===m.active?'Loaded':downloads?.models.some(y=>y.id===x.id&&!y.ready)?'Setup needed':store.forModel(x.id).input?'Draft':'Local';
    const last=rates.find(r=>r.model===x.id&&r.rate>0);
    return [x.name,`${state} · ${sizes[x.id]||Math.round(m.contexts[x.id]/1024)+'K'}${last?' · last '+format(last.rate,' tok/s',1):''}`,()=>pick(x.id)];
  }):[];
  if(finder==='all'){
    for(const page of ['Chat','History','Activity',...(downloads?['Downloads']:[]),'Settings']) jumps.push([page,page==='History'?'Ctrl+H':'Page',()=>setTab(page)]);
    if(!busy && id) jumps.push(['New chat','Ctrl+N',newChat]);
    if(!busy&&!m.active&&chosen)for(const k of windows)jumps.push([`Set context to ${k}`,'Selected model',()=>{setSizes({...sizes,[id]:k});setTab('Chat');}]);
  }
  async function refresh() {
    try {
      const d = await api.snapshot();
      setData(d);
      setOffline("");
      select((old) => old || d.monitor.active || d.models[0]?.id || "");
      setSamples((s) => [...s.slice(-69), d.gpu.busy_pct]);
    } catch (e) {
      setOffline("Model service unavailable · reconnecting");
    }
  }
  function replace(turn) {
    turn.update({
      rows: [
        ...turn.before,
        { role: "assistant", content: turn.text, reasoning: turn.reasoning },
      ],
    });
  }
  useEffect(() => {
    refresh();
    const interval = setInterval(refresh, 1500);
    const unsub = api.onDelta(({ text, reasoning }) => {
      const t = stream.current;
      if (!t) return;
      t.text += text || "";
      t.reasoning += reasoning || "";
      if (!frame.current) frame.current = requestAnimationFrame(() => {
        frame.current = null;
        if (stream.current === t) replace(t);
      });
    });
    return () => {
      clearInterval(interval);
      cancelAnimationFrame(frame.current);
      clearTimeout(timer.current);
      unsub();
    };
  }, []);
  useEffect(() => {
    if (follow.current) end.current?.scrollIntoView();
  }, [rows, id, tab, chat.key, finder]);
  async function action(label, fn) {
    if (busy) return;
    setBusy(label);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError(e.message);
    } finally {
      await refresh();
      setBusy("");
    }
  }
  async function load() {
    await api.load(id,useSaved ? undefined : parseInt(size),!!codingLimit && standard[id]===true);
  }
  const canSend = ready && !needsUnload && !chat.reading && (input.trim() || files.length);
  function submit() {
    if (!canSend) return;
    action(loaded ? "Generating" : "Loading model", async () => {
      if (!loaded) await load();
      setBusy("Generating");
      follow.current = true;
      const t = {
        update,
        before: [...rows, { role: "user", content: input.trim(), files }],
        text: "",
        reasoning: "",
      };
      stream.current = t;
      replace(t);
      update({input:'', files:[], fileError:''});
      try {
        await api.chat({
          model: id,
          messages: (instructions.trim() ? [{role:'system',content:instructions}, ...t.before] : t.before)
            .filter(x => x.content || x.files?.length)
            .map(({role, content, files = []}) => ({role, content:[content,
              ...files.map(f => `Attached file: ${f.name}\n${f.text}`)].filter(Boolean).join('\n\n')})),
          temperature: customTemp ?? 0.2,
          ...(temp>0 && topP!=null ? {top_p:topP} : {}),
          rf_default_temperature: customTemp === null,
          max_tokens: limit,
        });
        if (!t.text && !t.reasoning) throw Error("No reply received.");
      } catch (e) {
        if (!t.text && !t.reasoning) {
          update({rows, input, files});
        }
        throw e;
      } finally {
        if (t.text || t.reasoning) replace(t);
        stream.current = null;
      }
    });
  }
  async function copy(text) {
    await navigator.clipboard.writeText(text);
    notify(true);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => notify(false), 1400);
  }
  return (
    <div id="app" className={"live " + (light ? "light" : "")}>
      <header>
        <Zap size={19} fill="var(--brand)" color="var(--brand)" />
        <strong>Radeon Foundry</strong>
        <span className="muted mr-5 optional">Design Lab · 0.5 dev</span>
        <nav className="row" onClick={()=>find('')}>
          {["Chat", "Activity"].map((name, i) => (
            <button
              key={name}
              className={(tab ?? 'Chat') === name ? "on" : "muted"}
              onClick={() => setTab(name)}
            >
              {i ? <Activity size={15} /> : <MessageSquare size={15} />}
              {name}
            </button>
          ))}
          {disconnected && !downloads && <small className="amber">Reconnecting to downloads…</small>}
          {downloads && <button className={tab === 'Downloads' ? 'on' : 'muted'} onClick={() => setTab('Downloads')}>
            {downloads.busy && <i className="dot amber" />} Downloads
          </button>}
          {['Settings'].map(name=><button key={name} className={tab===name?'on':'muted'} onClick={()=>setTab(name)}>{name}</button>)}
        </nav>
        <button className="ml-auto" title="Ctrl+L for models only" onClick={()=>find('all')}><Search size={15}/> Find <kbd>Ctrl+K</kbd></button>
        <span className={"row " + (offline ? "amber" : "green")}>
          <i className="dot" />
          {offline || "Local service"}
        </span>
        <button title="Switch theme" onClick={() => theme(!light)}>
          {light ? <Moon size={16} /> : <Sun size={16} />}
        </button>
      </header>
      <div className="workspace">
        <aside className="stack overflow-auto p-3">
          <div className="between p-2">
            <h2>Local models</h2>
            <span className="mono muted">{models.length}</span>
          </div>
          <div className="overflow-auto min-h-0 flex-1">
            {models.map((x) => (
              <button
                disabled={!!busy}
                key={x.id}
                className={"model " + (id === x.id ? "selected" : "")}
                onClick={() => pick(x.id)}
              >
                <span className="between w-full">
                  {x.name}
                  {x.id === m.active && <i className="dot green" />}
                </span>
                <small>{(x.id === m.active && core?.route) || engineName(x)}</small>
                <small>
                  {Math.round(m.contexts[x.id] / 1024)}K ·{" "}
                  {x.id === m.active
                    ? "Loaded"
                      : downloads?.models.some(model => model.id === x.id && !model.ready)
                        ? 'Setup needed'
                      : history[x.id]?.length
                      ? `${history[x.id].length / 2} turns`
                      : "Available"}
                </small>
              </button>
            ))}
          </div>
          <div className="stack mt-auto p-2 shrink-0">
            <div className="between">
              <h2>Context window</h2>
              <small>{size}</small>
            </div>
            <fieldset disabled={!!busy}>
              <Tabs
                items={windows}
                val={size}
                set={(v) => setSizes({ ...sizes, [id]: v })}
              />
            </fieldset>
            {codingLimit && <fieldset disabled={!!busy || !!m.active}>
              <Tabs items={['Standard',codeLabel]} val={coding ? codeLabel : 'Standard'}
                set={v=>setStandard(old=>({...old,[id]:v==='Standard'}))}/>
              <small>{!coding ? 'General chat, reasoning and images' : id==='qwen4-35b' ? 'Text only. Thinking off. Use Standard for math and reasoning.' : 'Experimental · low reasoning · memory growth observed'}</small>
              {m.active ? <small className="block">Unload to change profile.</small> : coding && <small className="block">{g.vram_mib > codingLimit ? `Above ${codingLimit} MiB. Standard will load.` : `Idle VRAM: ${g.vram_mib > 0 ? Math.ceil(g.vram_mib) : '—'} / ${codingLimit} MiB`}</small>}
            </fieldset>}
            <button
              className="primary h-9"
              disabled={!ready || loaded || needsUnload}
              onClick={() => action("Loading model", load)}
            >
              {loaded ? <Check size={16} /> : <Play size={15} />}
              {loaded
                ? "Loaded"
                : needsUnload
                  ? "Unload first to switch"
                  : "Load model"}
            </button>
            <button
              disabled={!!offline || !!busy || !m.active}
              onClick={() => action("Unloading", () => api.unload())}
            >
              <Power size={14} /> Unload active model
            </button>
          </div>
        </aside>
        <main className="flex flex-col min-h-0 min-w-0">
          {tab === 'History' && !finder ? <History store={store} models={models} busy={!!busy} create={newChat}
            close={toggleHistory} open={c => {store.resume(c.model,c.key);pick(c.model);}}/> :
          finder ? <Finder key={finder} kind={finder} items={jumps} close={()=>find('')}/> : tab === 'Settings' ?
            <section className="section stack overflow-auto">
              <div className="between"><h2>Settings</h2><button className="box" onClick={()=>theme(!light)}>{light?'Dark':'Light'} theme</button></div>
              <LocalServer copy={copy} copied={copied}/>
              <p className="muted">Chat defaults apply to new messages until this window closes.</p>
              <Range label="Temperature" min={0} max={1.5} step={0.05} value={temp} change={setTemp}/>
              <Range label="Output limit" min={128} max={8192} step={128} value={limit} change={setLimit}/>
              <div className="row flex-wrap">{[['Precise',0,null,2048],['Balanced',0.5,0.9,2048],['Explore',0.9,0.95,4096]].map(([label,t,p,n])=><button className="box" key={label} onClick={()=>{setTemp(t);setTopP(p);setLimit(n);}}>{label}</button>)}</div>
              <label className="row"><input type="checkbox" checked={topP!==null} onChange={e=>setTopP(e.target.checked?0.9:null)}/> Customize Top P</label>
              {topP!==null && <Range label="Top P" min={0.05} max={1} step={0.05} value={topP} change={setTopP}/>}
              <small>Lower values narrow token choices. Applies at temperature above zero.</small>
              <label className="stack">System instructions<textarea className="box p-3" rows={6} value={instructions} onChange={e=>setInstructions(e.target.value)}/></label>
              <button className="box" onClick={()=>{setTemp(null);setTopP(null);setLimit(2048);setInstructions('');}}>Reset chat settings</button>
            </section> : tab === 'Downloads' && downloads ?
            <Downloads state={downloads} pending={pending} lastTarget={lastTarget.current}
              failure={disconnected ? 'Reconnecting to downloads…' : failure} start={startDownload} /> : <>
          <div className="between section">
            <h2>
              {log
                ? "Service activity"
                  : chosen?.name || (offline ? "Connecting to Foundry" : "No local models")}
            </h2>
            <div className="row">
              <button title="History (Ctrl+H)" onClick={toggleHistory}>History</button>
              {!log && <button title="Toggle editor (Ctrl+E)" aria-pressed={!!chat.split} disabled={!id} onClick={toggleEditor}>Editor</button>}
              <button title="New chat (Ctrl+N)" disabled={!!busy || !id} onClick={newChat}><Plus size={15} /> New chat</button>
            </div>
          </div>
          {log ? (
            <div className="p-5 overflow-auto">
              <h2>Recent requests</h2>
              <table>
                <thead>
                  <tr>
                    {["Time", "Model", "State", "Input", "Output", "tok/s"].map(
                      (s) => (
                        <th key={s}>{s}</th>
                      ),
                    )}
                  </tr>
                </thead>
                <tbody>
                  {rates.map((r, i) => (
                    <tr key={i}>
                      <td>{r.clock}</td>
                      <td>{r.model}</td>
                      <td>{r.state}</td>
                      <td>{r.prompt ?? "—"}</td>
                      <td>{r.output ?? "—"}</td>
                      <td>{format(r.rate, "", 1)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <h2 className="mt-8 mb-4">Engine events</h2>
              {m.events?.map((e, i) => (
                <p key={i} className="mono muted py-1">
                  {typeof e === 'string' ? e.replace(/\bKVMem\b/gi, 'RF Memory') : e}
                </p>
              ))}
            </div>
          ) : (
            <div className={chat.split ? 'chat-body split' : 'chat-body'}>
              <div className="flex flex-col min-h-0 min-w-0">
              <div
                className="transcript"
                onScroll={(e) => {
                  let n = e.currentTarget;
                  follow.current =
                    n.scrollHeight - n.scrollTop - n.clientHeight < 100;
                }}
              >
                {!rows.length && (
                  <div className="welcome stack">
                    <Terminal size={34} className="red" />
                    <h1>Work with {chosen?.name || "a local model"}</h1>
                    <p className="muted">
                      {loaded
                        ? `${profile} · ${size} · Ready for a prompt.`
                        : downloads && (missing || !chosen)
                          ? 'Open Downloads to verify or install a model.'
                        : needsUnload
                          ? "Unload the active model before switching model or context."
                          : `${profile} · ${size} · Loads on your first message.`}
                    </p>
                    {[
                      "Write a Python function with tests",
                      "Explain a GPU memory bottleneck",
                      "Calculate 14 × 8. Reply with only the number.",
                    ].map((s) => (
                      <button
                        className="box"
                        key={s}
                        disabled={!!busy || !id}
                        onClick={() => update({input:s})}
                      >
                        {s}
                        <ArrowUp size={14} />
                      </button>
                    ))}
                  </div>
                )}
                {rows.map((r, i) => (
                  <article key={i}>
                    <div className="between mb-2">
                      <b className={r.role === "user" ? "muted" : "red"}>
                        {r.role === "user" ? "You" : chosen?.name}
                      </b>
                      <div className="row">
                      {r.content && <button title="Append message to editor" onClick={() => update({split:true,
                        editor:chat.editor ? `${chat.editor}\n\n${r.content}` : r.content})}>Edit</button>}
                      {(r.content || r.reasoning) && <button
                        title="Copy message"
                        onClick={() => copy(r.content || r.reasoning)}
                      >
                        <Copy size={14} />
                      </button>}
                      </div>
                    </div>
                    {r.files?.map((f,j) => <details key={j}><summary>{f.name}</summary><pre>{f.text}</pre></details>)}
                    {r.reasoning && (
                      <details className="muted">
                        <summary>
                          Reasoning · {r.reasoning.length} characters
                        </summary>
                        {r.reasoning}
                      </details>
                    )}
                    <Markdown
                      s={r.content || (!r.reasoning && !r.files?.length ? "…" : "")}
                      copy={copy}
                    />
                  </article>
                ))}
                <div ref={end} />
              </div>
              <div className="p-4">
                <div className="box p-3">
                  <Attachments chat={chat} update={update} busy={!!busy || !id} picker={picker}/>
                  <textarea
                    ref={prompt}
                    readOnly={!!busy || !id}
                    aria-label="Prompt"
                    rows="3"
                    className="w-full bg-transparent p-1 resize-none"
                    placeholder="Ask your local model…"
                    value={input}
                    onChange={e => update({input:e.target.value})}
                    onKeyDown={(e) => {
                      if (
                        e.key === "Enter" &&
                        !e.shiftKey &&
                        !e.nativeEvent.isComposing
                      ) {
                        e.preventDefault();
                        submit();
                      }
                    }}
                  />
                  <div className="between">
                    <small>
                      {copied
                        ? "Copied"
                        : busy ||
                          "Enter to send · Shift + Enter for a new line"}
                    </small>
                    {busy === "Generating" ? (
                      <button onClick={() => api.cancel()}>
                        <Square size={14} /> Stop
                      </button>
                    ) : (
                      <button
                        className="primary"
                        disabled={!canSend}
                        onClick={submit}
                      >
                        Send <ArrowUp size={14} />
                      </button>
                    )}
                  </div>
                </div>
              </div>
              </div>
              {chat.split && <Editor chat={chat} update={update} append={append} busy={!!busy}/>}
            </div>
          )}
          {error && (
            <div role="alert" className="red px-5 pb-3 break-words">
              {error}
            </div>
          )}
          </>}
        </main>
        <aside className="overflow-auto">
          <div className="section stack">
            <h2 className="row">
              <Cpu size={16} /> RX 9070 XT
            </h2>
            <div className="between">
              <span>VRAM</span>
              <output>{gib(g.vram_mib)}</output>
            </div>
            <meter min="0" max={g.total_mib || 1} value={g.vram_mib || 0} />
            <small>{format(m.headroom, " MiB")} to board limit</small>
            <div className="between">
              <span>GPU usage</span>
              <output>{format(g.busy_pct, "%")}</output>
            </div>
            <svg
              width="100%"
              height="54"
              viewBox="0 0 280 54"
              preserveAspectRatio="none"
            >
              <path d="M0 14H280 M0 27H280 M0 40H280" stroke="var(--border)" />
              <polyline
                fill="none"
                stroke="var(--red)"
                strokeWidth="2"
                points={samples
                  .map(
                    (v, i) =>
                      `${280 - (samples.length - 1 - i) * 4},${52 - v * 0.5}`,
                  )
                  .join(" ")}
              />
            </svg>
            {[
              ["Temperature", format(g.temp_c, " °C")],
              ["Board power", format(g.power_w, " W")],
              ["Available RAM", gib(g.ram_available_mib)],
              ["Last decode", format(recent?.rate, " tok/s", 1)],
              ...(recent?.output && Number.isFinite(recent.elapsed) ? [["Last reply",`${recent.output} tokens · ${recent.elapsed.toFixed(1)} s`]] : []),
            ].map(([k, v]) => (
              <div className="between" key={k}>
                {k}
                <output>{v}</output>
              </div>
            ))}
          </div>
          <div className="section stack">
            <h2>Generation</h2>
            {core ? (
              <>
                <div className="between">Current engine <span>{core.route || '—'}</span></div>
                <div className="between">Policy <span>{core.policy}</span></div>
                {core.reason && <small className="break-words">{core.reason}</small>}
              </>
            ) : chosen && <div className="between">Engine <span>{engineName(chosen) || '—'}</span></div>}
            <Range
              label="Temperature"
              min={0}
              max={1.5}
              value={temp}
              step={0.05}
              change={setTemp}
            />
            <Range
              label="Output limit"
              min={128}
              max={8192}
              value={limit}
              step={128}
              change={setLimit}
            />
            <small>
              Includes reasoning tokens. Chat history stays in this window.
            </small>
          </div>
          <Insights data={offline ? {} : {...data,models:models.map(x=>({...x,ready:downloads?.models.find(y=>y.id===x.id)?.ready}))}} id={id} samples={samples}/>
        </aside>
      </div>
      <footer className="between">
        <span>{offline || busy || m.current?.state || "Idle"}</span>
        <span>
          {[active?.name || m.active || "No active model", core?.route || engineName(active), `${m.waiting || 0} queued`].filter(Boolean).join(' · ')}
        </span>
        <Credits copy={copy} />
      </footer>
    </div>
  );
}
