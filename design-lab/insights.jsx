import React from "react";

// auto_resources.py: host GiB including the OS reserve, idle VRAM MiB.
const budgets = new Map([
  ["qwen4-35b", [18, 2000]],
  ["inkling-2-mini", [18, 1800]],
  ["gemma4-26b", [18, 1800]],
  ["nemotron-cascade-3-30b", [22, 2000]],
  ["qwen38-122b", [50, 1400]],
  ["muse-glimmer-30b", [22, 1200]],
  ["mistral5-nano-95b", [42, 2000]],
]);

function suggestion(data, id) {
  const { total_mib: total, vram_mib: used, ram_available_mib: ram } = data.gpu || {};
  if (data.monitor?.active) return "Unload to check idle memory for another model.";
  if (!Number.isFinite(ram) || ram <= 0 || total < 16000 || total > 16384)
    return "Requires RAM readings and a supported 16 GiB GPU.";

  let best;
  for (const model of data.models || []) {
    const budget = budgets.get(model.id);
    if (!budget || model.ready === false) continue;
    const [minimum, ceiling] = budget;
    const spare = ram / 1024 - minimum;
    const tight = spare < 4 && ["qwen4-35b", "gemma4-26b"].includes(model.id);
    const limit = tight ? 1250 : ceiling;
    if (spare < 0 || used > limit) continue;
    if (!best || model.id === id || minimum < best.minimum)
      best = { name: model.name || model.id, minimum, limit };
    if (model.id === id) break;
  }
  if (!best) return "Check the catalog or free RAM and VRAM before loading.";
  return <>
    <span className="block">{best.name}</span>
    <small>{best.minimum} GiB RAM minimum · idle VRAM ≤ {best.limit} MiB. Check installation before loading.</small>
  </>;
}

export default function Insights({ data, id, samples }) {
  // samples tracks GPU utilization. Only completed monitor rows measure decode speed.
  const rates = (data.monitor?.rows || [])
    .filter(r => r.model === id && (r.state == null || r.state === "Done") &&
      Number.isFinite(r.rate) && r.rate > 0)
    .slice(0, 24).reverse().map(r => r.rate);
  const peak = Math.max(0, ...rates);
  const name = data.models?.find(m => m.id === id)?.name || id;
  const { total_mib: total, vram_mib: used } = data.gpu || {};
  const measured = Number.isFinite(total) && Number.isFinite(used) && used > 0 && used <= total;
  return <div className="section stack" style={{ overflowWrap: "anywhere" }}>
    <h2>Decode history</h2>
    <small>{name}</small>
    {peak > 0 ? <>
      <svg width="100%" height="42" viewBox="0 0 200 42" preserveAspectRatio="none"
        role="img" aria-label={`${name}, oldest to newest in tok/s: ${rates.map(v => v.toFixed(1)).join(", ")}`}>
        <path d="M3 3H197 M3 21H197 M3 39H197" stroke="var(--border)" />
        <polyline fill="none" stroke="var(--red)" strokeWidth="1.8" strokeLinejoin="round"
          points={rates.map((v, i) =>
            `${197 - 194 * (rates.length - 1 - i) / Math.max(1, rates.length - 1)},${39 - 36 * (v / peak)}`
          ).join(" ")} />
        <circle cx="197" cy={39 - 36 * (rates[rates.length - 1] / peak)} r="2.7" fill="var(--red)" />
      </svg>
      <small>{rates.length} {rates.length === 1 ? "run" : "runs"} · 0–{peak.toFixed(1)} tok/s</small>
    </> : <small>Send a message to record a decode rate.</small>}
    <h2>Model suggestion</h2>
    {measured ? <>
      <div className="between">VRAM headroom <output>{Math.round(Math.min(15850, total) - used)} MiB</output></div>
      {suggestion(data, id)}
    </> : <small>Waiting for local GPU readings.</small>}
  </div>;
}
