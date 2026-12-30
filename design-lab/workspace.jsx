import React, { useRef, useState } from 'react';
import { Paperclip, Pin, Plus, X } from 'lucide-react';

const empty = {rows: [], input: '', files: [], editor: '', folder: '', code: true};

// Each model resumes its last selected conversation. Async updates retain the
// originating key even when a file read finishes after switching chats.
export function useChats(model) {
  const [chats, setChats] = useState({});
  const [current, setCurrent] = useState({});
  const [folders, setFolders] = useState([]);
  const serial = useRef(0);
  const keyFor = id => current[id] ?? `first:${id}`;
  const key = keyFor(model);
  function update(change, target = key) {
    const updated = Date.now();
    setChats(prev => {
      const chat = prev[target] ?? {...empty, key: target, model};
      const patch = typeof change === 'function' ? change(chat) : change;
      return {...prev, [target]: {...chat, updated, ...patch}};
    });
  }
  function resume(id, target) {
    setCurrent(prev => ({...prev, [id]: target}));
  }
  return {chat: chats[key] ?? {...empty, key}, chats, folders, setFolders, update, resume,
    forModel: id => chats[keyFor(id)] ?? empty,
    create: () => resume(model, `chat:${++serial.current}`)};
}

export function History({store, models, open, busy, close, create}) {
  const [query, search] = useState('');
  const [folder, filter] = useState('');
  const [name, rename] = useState('');
  const {chats, folders, setFolders, update, chat} = store;
  const names = new Map(models.map(m => [m.id, m.name]));
  const term = query.trim().toLowerCase();
  const matches = Object.values(chats).filter(c => {
    if (folder && c.folder !== folder) return false;
    if (!(c.rows.length || c.input || c.files.length || c.editor || c.pinned || c.folder)) return false;
    const includes = s => s?.toLowerCase().includes(term);
    const matchesFile = f => includes(f.name) || includes(f.text);
    return !term || [names.get(c.model), c.folder, c.input, c.editor].some(includes) ||
      c.files.some(matchesFile) || c.rows.some(r => includes(r.content) || r.files?.some(matchesFile));
  }).sort((a,b) => Number(!!b.pinned) - Number(!!a.pinned) || b.updated - a.updated);
  function addFolder() {
    const value = name.trim();
    if (!value) return;
    if (!folders.includes(value)) setFolders([...folders, value]);
    rename('');
  }
  const options = folders.map(f => <option key={f}>{f}</option>);
  return <section className="chat-history stack min-h-0 p-5" onKeyDown={e => {
    if (e.key === 'Escape' && !e.nativeEvent.isComposing) close();
  }}>
    <div className="between"><h2>History</h2><div className="row">
      <button disabled={busy} onClick={create}><Plus size={15}/> New chat <kbd>Ctrl+N</kbd></button>
      <button onClick={close}>Close · Esc</button>
    </div></div>
    <small>Chats and drafts disappear when you close or reload this window.</small>
    <div className="row">
      <input autoFocus type="search" aria-label="Search chats" placeholder="Search chats, drafts or models" value={query}
        onChange={e => search(e.target.value)} onKeyDown={e => {
          if (e.key === 'Enter' && !busy && matches.length && !e.nativeEvent.isComposing) open(matches[0]);
        }}/>
      <select aria-label="Filter by folder" value={folder} onChange={e => filter(e.target.value)}>
        <option value="">All folders</option>{options}
      </select>
    </div>
    <div className="row">
      <input aria-label="New folder name" placeholder="New folder name" maxLength={48} value={name}
        onChange={e => rename(e.target.value)} onKeyDown={e => {if (e.key === 'Enter' && !e.nativeEvent.isComposing) addFolder();}}/>
      <button className="box" disabled={!name.trim()} onClick={addFolder}>Add folder</button>
    </div>
    <div className="overflow-auto min-h-0 p-1">
      {matches.map(c => {
        const first = c.rows[0];
        const title = (first?.content || first?.files?.[0]?.name || c.input || c.files[0]?.name || c.editor || '').trim().slice(0,100) || 'Untitled chat';
        return <div key={c.key} className="row chat-entry" aria-current={chat.key === c.key}>
          <button disabled={busy} onClick={() => open(c)} className="chat-title">
            <strong>{title}</strong><small>{names.get(c.model) || c.model} · {c.rows.length / 2} turns{c.input || c.files.length ? ' · Draft' : ''}</small>
          </button>
          <select aria-label={`Folder for ${title}`} value={c.folder} onChange={e => update({folder:e.target.value}, c.key)}>
            <option value="">Unfiled</option>{options}
          </select>
          <button title={c.pinned ? 'Unpin chat' : 'Pin chat'} aria-pressed={!!c.pinned} onClick={() => update({pinned:!c.pinned}, c.key)}>
            <Pin size={15} fill={c.pinned ? 'currentColor' : 'none'}/>
          </button>
        </div>;
      })}
      {!matches.length && <p className="muted">{term || folder ? 'No matching chats.' : 'Start a chat to see it here.'}</p>}
    </div>
  </section>;
}

export function Editor({chat, update, append, busy}) {
  return <section className="draft-editor stack" aria-label="Editor">
    <div className="between">
      <select aria-label="Editor mode" value={chat.code ? 'Code' : 'Document'} onChange={e => update({code:e.target.value === 'Code'})}>
        <option>Code</option><option>Document</option>
      </select>
      <button title="Close editor (Ctrl+E)" onClick={() => update({split:false})}><X size={16}/></button>
    </div>
    <textarea autoFocus aria-label="Editor text" className={chat.code ? 'mono' : ''} wrap={chat.code ? 'off' : 'soft'}
      onKeyDown={e => {
        if (e.nativeEvent.isComposing) return;
        if (e.key === 'Escape') update({split:false});
        if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
          e.preventDefault();
          if (!busy && !e.repeat && chat.editor.trim()) append();
        }
      }}
      spellCheck={false} value={chat.editor} onChange={e => update({editor:e.target.value})}
      placeholder="Type here or use Edit on a message."/>
    <button className="box" title="Copy to prompt (Ctrl+Enter)" disabled={busy || !chat.editor.trim()} onClick={append}>Copy to prompt</button>
  </section>;
}

export function Attachments({chat, update, busy, picker}) {
  async function attach(event) {
    const files = Array.from(event.target.files);
    event.target.value = '';
    if (!files.length) return;
    update({reading:true, fileError:''});
    try {
      const all = [...chat.files, ...files];
      if (all.length > 8 || all.reduce((sum,f) => sum + f.size,0) > 65536) {
        update({fileError:'Choose up to 8 files totaling 64 KiB or less.'});
        return;
      }
      const decoder = new TextDecoder('utf-8', {fatal:true});
      const added = await Promise.all(files.map(async file => {
        const text = decoder.decode(await file.arrayBuffer());
        if (!text.trim() || /[\x00-\x08\x0b\x0e-\x1f]/.test(text)) throw Error();
        return {name:file.name.replace(/[\r\n]/g,' '), size:file.size, text};
      }));
      update(c => ({files:[...c.files, ...added]}));
    } catch {
      update({fileError:'Could not attach selection. Choose readable, nonempty UTF-8 text files.'});
    } finally {
      update({reading:false});
    }
  }
  return <div className="row flex-wrap file-list">
    <input ref={picker} hidden type="file" multiple disabled={busy || chat.reading} onChange={attach}/>
    <button disabled={busy || chat.reading} title="Attach UTF-8 text · 64 KiB total (Ctrl+O)" onClick={() => picker.current.click()}>
      <Paperclip size={14}/>{chat.reading ? 'Reading…' : 'Attach'}
    </button>
    {chat.files.map((f,i) => <button key={i} className="box" disabled={busy || chat.reading} title={`Remove ${f.name}`}
      onClick={() => update({files:chat.files.filter((_,j) => j !== i), fileError:''})}><span>{f.name}</span><X size={13}/></button>)}
    {chat.fileError && <small role="alert" className="red">{chat.fileError}</small>}
  </div>;
}
