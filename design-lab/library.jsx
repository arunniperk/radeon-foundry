import React, { useState } from 'react';
import { Check } from 'lucide-react';
import catalog from '../runtime/model_catalog05.json';

function fileSize(bytes) {
  const unit = Math.min(4, Math.floor(Math.log2(Math.max(1, bytes)) / 10));
  return (bytes / 1024 ** unit).toFixed(unit ? 2 : 0) + [' B', ' KiB', ' MiB', ' GiB', ' TiB'][unit];
}

// A pack can include a separately pinned assistant. The service reports no installed revision.
const pins = new Map(Object.entries(catalog).map(([id, { files }]) => {
  const revisions = new Set(files.map(file => file.url.split('/resolve/')[1].slice(0, 10)));
  return [id, {
    bytes: files.reduce((sum, file) => sum + file.size, 0),
    label: `${files.length} ${files.length === 1 ? 'file' : 'files'} · Pinned: ${[...revisions].join(', ')}`,
  }];
}));

function pinLabel(model) {
  const pin = pins.get(model.id);
  if (!pin) return 'No bundled pin';
  return pin.bytes === model.bytes ? pin.label : 'Size differs from bundled manifest';
}

const upstreamLabels = { current: 'Upstream current', changed: 'Upstream changed', unknown: 'Upstream unknown', checking: 'Checking upstream…' };

function ProfileAction({ model, locked, running, action, start }) {
  const [choice, choose] = useState(model.profile);
  const saved = model.profiles.find(p => p.id === model.profile);
  const option = model.profiles.find(p => p.id === choice) || saved;
  return <div className="w-full">
    <div className="row flex-wrap">
      <label className="row">Profile
        <select aria-label={`Profile for ${model.name}`} disabled={locked} value={option.id} onChange={e => choose(e.target.value)}>
          {model.profiles.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
      </label>
      <button className="primary" disabled={locked} onClick={() => start(model.id, option.id)}>
        {model.ready ? running ? 'Applying…' : 'Apply profile' : running ? action : 'Install with profile'}
      </button>
      {model.ready && <button className="box" disabled={locked} onClick={() => start(model.id)}>Repair</button>}
      <small>Saved: {saved.name}</small>
    </div>
    <small className="block mt-1">{option.window ? `${option.window}K context · ` : ''}{option.description}</small>
  </div>;
}

export default function Downloads({ state, pending, failure, lastTarget, start }) {
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState('all');
  const { engines, models, active, busy, message, error, updates } = state;
  const checking = pending === 'updates' || updates?.checking;
  const installing = pending === 'engines' || (busy && active === 'engines');
  const locked = busy || !!pending || failure?.startsWith('Reconnecting');
  const ready = models.filter(m => m.ready);
  const total = rows => fileSize(rows.reduce((sum, m) => sum + m.bytes, 0));
  const term = query.trim().toLowerCase();
  const visible = models.filter(m => (filter === 'all' || m.ready === (filter === 'ready')) &&
    [m.name, m.format, m.engine, pinLabel(m)].some(value => value?.toLowerCase().includes(term)));

  return <div className="overflow-auto">
    <section className="section stack">
      <div className="between">
        <h2>Engine setup</h2>
        {models.some(m => !m.missing_bytes && !m.engine_ready) && !installing &&
          <button className="box" disabled={locked} onClick={() => start('engines')}>Retry setup</button>}
      </div>
      <div className="row flex-wrap">
        {engines.map(e => <span key={e.name} className="row mr-3">
          <i className={'dot ' + (e.ready ? 'green' : 'amber')} />
          {e.name} · {e.ready ? 'Ready' : installing ? 'Setting up…' : 'Missing'}
        </span>)}
      </div>
      {installing && <progress aria-label="Setting up engines" />}
      {updates && <div className="between flex-wrap">
        <div role="status">
          <strong>{checking ? 'Checking upstream…' : updates.checked_at ? `Checked ${new Date(updates.checked_at * 1000).toLocaleString()}` : 'Awaiting automatic check'}</strong>
          <p className="muted">App: {updates.app} · Engines changed: {updates.changed_engines} · Checks unavailable: {updates.unavailable}</p>
        </div>
        <button className="box" disabled={locked || checking} onClick={() => start('updates')}>Refresh updates</button>
      </div>}
      <div role="status" className="break-words">
        {failure || error ? <p className="red">{failure || error}</p> : message || (busy && 'Downloading…')}
      </div>
    </section>
    <section className="section stack">
      <div className="between flex-wrap">
        <h2>Model library</h2>
        <strong>{ready.length} of {models.length} ready · {total(ready)} verified / {total(models)} catalog</strong>
      </div>
      <p className="muted">Verified storage counts source files in ready models only. Engines, prepared copies and partial downloads are excluded.</p>
      <p className="muted">Pins show expected revisions. Upstream changes leave installed files in place.</p>
      {models.some(m => m.profiles) && <p>Applying or installing saves the profile for the next load. Changing the context window overrides it.</p>}
      <p className="muted">Repair runs setup again, reuses verified files and may download missing files. Conflicting files are preserved.</p>
      <div className="row flex-wrap">
        <input type="search" aria-label="Search models" className="min-w-0 flex-1" placeholder="Search models, formats, engines or pins"
          value={query} onChange={e => setQuery(e.target.value)} />
        <select aria-label="Model readiness" value={filter} onChange={e => setFilter(e.target.value)}>
          <option value="all">All models</option><option value="ready">Ready</option><option value="setup">Needs setup</option>
        </select>
      </div>
      {!visible.length && <p role="status">No matching models. Try another search or readiness filter.</p>}
    </section>
    {visible.map(model => {
      const running = pending === model.id || (busy && active === model.id);
      const done = Math.max(0, model.bytes - model.missing_bytes);
      const retry = (error || failure) && (active || lastTarget) === model.id;
      const action = running ? (model.missing_bytes ? 'Downloading…' : 'Preparing…') : retry ? 'Retry' :
        model.ready ? 'Repair' : !model.missing_bytes ? (model.engine_ready ? 'Verify & repair' : 'Install engine') : done ? 'Resume' : 'Download';
      return <div className="section between flex-wrap" key={model.id}>
        <div className="min-w-0 flex-1">
          <strong className="break-words">{model.name}</strong>
          <p className="muted">{model.format} · {fileSize(model.bytes)} total
            {!model.ready && (model.missing_bytes ? ` · ${fileSize(model.missing_bytes)} remaining` : ' · Setup needed')}</p>
          <small>{model.engine} · {model.engine_ready ? 'Engine ready' : 'Engine included'}</small>
          <small className="block break-words">{pinLabel(model)}</small>
          {model.upstream && <small className={model.upstream === 'changed' ? 'amber' : 'muted'}>{upstreamLabels[model.upstream]}</small>}
          {running && <progress aria-label={model.name} max={model.bytes || 1} value={model.missing_bytes && done || undefined} />}
        </div>
        {model.ready && <span className="green row"><Check size={15} /> Ready</span>}
        {model.profiles ? <ProfileAction key={model.profile} {...{ model, locked, running, action, start }} /> :
          <button className={model.ready ? 'box' : 'primary'} disabled={locked} onClick={() => start(model.id)}>{action}</button>}
      </div>;
    })}
  </div>;
}
