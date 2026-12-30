import React, { useRef } from 'react';
import notices from '../THIRD_PARTY_NOTICES.md';

const engines = [
  [/qwen[ _-]*4/i, 'RF HIP STQ'],
  [/inkling/i, 'RF HIP DSpark'],
  [/gemma/i, 'RF HIP Accelerated'],
  [/cascade/i, 'RF HIP Standard'],
  [/qwen[ _-]*3[._-]?8/i, 'RF HIP Hybrid'],
  [/mistral|muse/i, 'RF HIP Vector'],
];

export function engineName(model) {
  return engines.find(([pattern]) => pattern.test(`${model?.id} ${model?.name}`))?.[1] ?? 'RF HIP';
}

// Keep the full attribution index available verbatim outside the profile list.
const licenses = notices.split('\n').filter(line => line.startsWith('| RF ')).map(line => {
  const [, profile, , license] = line.split('|');
  return `${profile.trim()} · ${license.trim()}`;
}).join('\n');

export function Credits({ copy }) {
  const dialog = useRef(null);
  return <>
    <button aria-haspopup="dialog" onClick={() => dialog.current.showModal()}>Credits</button>
    <dialog ref={dialog} aria-labelledby="credits-title" onKeyDown={e => e.stopPropagation()}>
      <div className="between mb-3">
        <h2 id="credits-title">Credits and third-party notices</h2>
        <button onClick={() => dialog.current.close()}>Close</button>
      </div>
      <p>RF profiles use third-party software. Original authors retain their rights.</p>
      <div tabIndex={0} role="region" aria-label="Profile licenses"
        className="max-h-[65vh] overflow-auto whitespace-pre-wrap break-words text-sm select-text">{licenses}</div>
      <button onClick={() => copy(notices)}>Copy full credits and third-party notices</button>
    </dialog>
  </>;
}
