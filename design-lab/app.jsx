import React, { useState as state, useEffect as effect, useRef } from "react";
import { createRoot } from "react-dom/client";
import { Credits, engineName } from './branding.jsx';
import {
  Activity,
  ArrowUp,
  Brain,
  ChartNoAxesCombined,
  Check,
  ChevronDown,
  Clipboard,
  Code2,
  Copy,
  Cpu,
  Database,
  FileImage,
  Gauge,
  HardDrive,
  Image,
  Layers,
  MessageSquare,
  Monitor,
  Moon,
  PanelLeft,
  PanelRight,
  Pin,
  Play,
  Plus,
  Power,
  RefreshCw,
  Search,
  Server,
  Settings2,
  SlidersHorizontal,
  Square,
  Sun,
  Terminal,
  Timer,
  TriangleAlert,
  Unplug,
  Wrench,
  X,
  Zap,
} from "lucide-react";
const endpoint = "http://127.0.0.1:8000/v1/models";
const models = [
  ["Qwen4 35B", "A3B", "STQ 3-bit", 12.3, 40, 48, 0.48],
  ["Gemma 4 26B", "A4B", "Q4_0", 13.45, 30, 64, 0.52],
  ["Inkling 2 Mini", "MoE", "IQ3_XXS", 12.7, 36, 48, 0],
  ["Nemotron Cascade-3 30B", "A3B", "IQ4_XS", 16.71, 52, 12, 0],
  ["Muse Glimmer 30B", "MoE", "Q4_K_M", 17.8, 48, 96, 0.71],
  ["Mistral 5 Nano", "A7B", "IQ3_XXS", 36.2, 64, 96, 0],
  ["Qwen3.8 122B", "MoE", "IQ2_XS", 43.9, 80, 128, 0],
].map(([name, active, q, gb, l, k, vision]) => ({
  name,
  active,
  q,
  gb,
  l,
  k,
  vision,
  file: name.toLowerCase().replaceAll(" ", "-") + "-" + q + ".gguf",
}));
const gpus = [
  ["RX 9070 XT", "gfx1201", 16, "4.0 ×16"],
  ["RX 7900 XT", "gfx1100", 20, "4.0 ×16"],
  ["Radeon Graphics", "gfx1036", 0, "Shared"],
];
const defaults = {
  virtual: false,
  work: 8,
  hostLimit: 8,
  disk: 0,
  m: 0,
  ctx: 32,
  kv: "q8_0",
  ngl: 40,
  guard: 1.5,
  mm: true,
  batch: 512,
  ub: 128,
  slots: 1,
  fa: true,
  backend: "ROCm",
  gpu: 0,
  os: "Linux",
  override: "",
  extra: "",
};
function plan(c) {
  const m = models[c.m],
    cap = gpus[c.gpu][2],
    weights = (m.gb * c.ngl) / m.l,
    full = ((c.ctx * m.k) / 1024) * { f16: 1, q8_0: 34 / 64, q4_0: 18 / 64 }[c.kv] * c.slots,
    active = c.virtual ? Math.min(c.ctx, c.work + 0.5) : c.ctx,
    kv = (full * active) / c.ctx,
    history = c.virtual ? full : 0,
    spill = Math.max(0, history - c.hostLimit),
    shortfall = Math.max(0, spill - c.disk),
    mm = c.mm ? m.vision : 0,
    scratch = 0.19 + c.ub / 2048 + c.batch / 8192 + (c.fa ? 0 : 0.32),
    used = weights + kv + mm + scratch,
    left = cap - used - c.guard;
  return {
    weights,
    kv,
    full,
    active,
    history,
    spill,
    shortfall,
    mm,
    scratch,
    used,
    left,
    cap,
    host: m.gb - weights,
  };
}
function fit(c, i) {
  const m = models[i],
    p = plan({ ...c, m: i, mm: !!m.vision, ngl: m.l });
  return p.shortfall > 0
    ? ["red", "Cache too large"]
    : p.left >= 0
      ? ["green", "Fits in VRAM"]
      : p.left + m.gb < 0 || m.gb > p.cap * 2
        ? ["red", "Exceeds VRAM"]
        : ["amber", "Partial offload"];
}
const fmt = (n) => n.toFixed(2),
  KB = [2, 4, 8, 16, 32, 64, 128, 256],
  logo = (
    <svg width="25" height="24" viewBox="0 0 32 30" aria-hidden="true">
      <path fill="#E31837" d="M0 27 10 3h22l-3 7H15L8 27zm11 0 6-14h11l-3 7h-4l5 7h-9l-3-5-2 5Z" />
    </svg>
  );
const intro = "How can I double my context window without squeezing the desktop out of VRAM?";
const answer =
  "Switch the KV cache from **f16** to **q8_0** before increasing the context. The model weights stay unchanged.\n\nFor a 32K window with a 48 KiB/token cache, this is the approximate memory cost:\n```python\ndef kv_gib(tokens, kib_per_token, ratio):\n    return tokens * kib_per_token * ratio / 1024**2\n\nfp16 = kv_gib(32768, 48, 1)       # 1.50 GiB\nq8   = kv_gib(65536, 48, 34/64)   # 1.59 GiB\n```\nThat gives you **twice the context** for around 96 MiB extra. Check the guard line in the inspector before loading.";
const initial = [
  ["KV cache on RDNA 4", intro, answer],
  [
    "Review a HIP kernel",
    "Where should I start profiling?",
    "Measure **kernel time** and copy time separately. Keep the model, prompt and VRAM reserve fixed.",
  ],
  [
    "Tune a local API",
    "Where is my local endpoint?",
    `Use \`${endpoint}\` to list models. This preview does not bind a port.`,
  ],
  [
    "Compare quantizations",
    "What changes with Q4?",
    "Smaller quantized caches use less VRAM. Verify retrieval quality at the longest context you actually need.",
  ],
].map(([name, q, a], i) => ({
  name,
  pin: !i,
  turns: [
    {
      q,
      a,
      model: models[0].name,
      thought: "Compare storage per token, including the scale metadata in each quantized block.",
      tool: !i,
      rate: 174.1,
      pref: 1862,
      ttft: 284,
      tokens: 3184,
      limit: 32768,
    },
  ],
}));
function Btn({ icon: I, label, ...rest }) {
  return (
    <button title={label} aria-label={label} {...rest}>
      <I size={16} />
    </button>
  );
}
function Tabs({ items, val, set }) {
  return (
    <div className="grouped">
      {items.map((t) => (
        <button
          className={val === t ? "selected" : ""}
          aria-pressed={val === t}
          onClick={() => set(t)}
          key={t}
        >
          {t}
        </button>
      ))}
    </div>
  );
}
function Range({ label, value, min, max, step = 1, change, display }) {
  return (
    <label className="block">
      <span className="between mb-1">
        {label}
        <output>{display ?? value}</output>
      </span>
      <input
        aria-label={label}
        type="range"
        {...{ value, min, max, step }}
        onChange={(e) => change(+e.target.value)}
      />
    </label>
  );
}
function Switch({ label, value, set }) {
  return (
    <div className="between">
      {label}
      <button
        className="toggle"
        aria-label={label}
        role="switch"
        aria-checked={value}
        onClick={() => set(!value)}
      />
    </div>
  );
}
function Modal({ title, close, children }) {
  const d = useRef();
  effect(() => {
    d.current.showModal();
    return () => d.current?.close();
  }, []);
  return (
    <dialog
      aria-label={title}
      ref={d}
      onCancel={close}
      onClick={(e) => {
        if (e.target === d.current) close();
      }}
    >
      <div onClick={(e) => e.stopPropagation()} className="stack">
        <div className="between">
          <h1>{title}</h1>
          <Btn icon={X} label="Close" onClick={close} />
        </div>
        {children}
      </div>
    </dialog>
  );
}
function Stats({ hot, busy, host }) {
  const [t, tick] = state(0);
  effect(() => {
    const h = setInterval(() => tick((x) => x + 1), 1000);
    return () => clearInterval(h);
  }, []);
  return (
    <div className="section stack">
      <div className="between">
        <h2>Telemetry</h2>
        <small className={hot ? "red" : "green"}>{hot ? "⚠ Throttled" : "✓ No throttling"}</small>
      </div>
      <div className="grid grid-cols-2 gap-2">
        {[
          ["Socket power", busy ? 275 : 96, 16, " W / 304"],
          ["GFX activity", busy ? 91 : 24, 8, "%"],
          ["Edge temp", hot ? 85 : 54, 3, " °C"],
          ["Memory temp", hot ? 101 : 78, hot ? 0 : 3, " °C"],
          ["GFX clock", busy ? 2850 : 1470, 110, " MHz"],
          ["Memory clock", 2350, 40, " MHz"],
          ["GTT used", 0.86, 0.08, " GiB"],
          ["Host weights", host, 0, " GiB"],
        ].map(([name, n, j, u], i) => {
          let data = Array.from(
            { length: 36 },
            (_, k) =>
              n +
              j *
                (0.58 * Math.sin((k + t) * 0.64 + i) +
                  0.32 * Math.sin((k + t) * 2.23 + i) +
                  0.1 * Math.cos((k + t) * 0.2)),
          );
          let line = data.map((v, k) => `${k * 4},${14 - ((v - n) * 11) / (j || 1)}`).join(" ");
          let col = hot && i === 3 ? "var(--red)" : i % 2 ? "var(--blue)" : "var(--ok)";
          return (
            <div key={name} className="metric">
              <small>{name}</small>
              <strong>
                {data.at(-1).toFixed(i > 5 ? 2 : 0)}
                <small>{u}</small>
              </strong>
              <svg viewBox="0 0 140 28" width="100%" height="25" preserveAspectRatio="none">
                <polygon points={"0,28 " + line + " 140,28"} fill={col} opacity=".08" />
                <polyline points={line} fill="none" stroke={col} strokeWidth="1.6" />
              </svg>
            </div>
          );
        })}
      </div>
      <small>GTT is system memory mapped to the GPU. Host weights are estimated separately.</small>
    </div>
  );
}
function Markdown({ s, copy }) {
  return s.split("```").map((v, i) => {
    if (i % 2) {
      let [lang, ...lines] = v.split("\n");
      return (
        <div key={i} className="codebox">
          <div className="between">
            <span className="row mono muted">
              <Code2 size={15} />
              {lang}
            </span>
            <button className="tiny" onClick={() => copy(lines.join("\n"))}>
              <Copy size={13} /> Copy
            </button>
          </div>
          <pre>
            {lines
              .join("\n")
              .trimEnd()
              .split(/(#[^\n]*|\b(?:def|return|if|else|import)\b|\b\d+\b)/g)
              .map((w, j) => (
                <span
                  key={j}
                  style={{
                    color: w.startsWith("#")
                      ? "var(--dim)"
                      : /^\d/.test(w)
                        ? "var(--blue)"
                        : j % 2
                          ? "var(--violet)"
                          : undefined,
                  }}
                >
                  {w}
                </span>
              ))}
          </pre>
        </div>
      );
    }
    return v
      .trim()
      .split("\n\n")
      .map(
        (x, j) =>
          x && (
            <p key={`${i}-${j}`}>
              {x
                .split(/(\*\*.*?\*\*|`.*?`)/g)
                .map((w, k) =>
                  w.startsWith("**") ? (
                    <b key={k}>{w.slice(2, -2)}</b>
                  ) : w.startsWith("`") ? (
                    <code key={k}>{w.slice(1, -1)}</code>
                  ) : (
                    w
                  ),
                )}
            </p>
          ),
      );
  });
}
function App() {
  const [c, config] = state(defaults),
    [tab, T] = state("Hardware"),
    [page, P] = state("Chat"),
    [modal, M] = state(""),
    [light, L] = state(false),
    [left, A] = state(256),
    [right, B] = state(332),
    [showL, SL] = state(true),
    [showR, SR] = state(true),
    [search, F] = state(""),
    [filter, H] = state("All"),
    [chats, C] = state(initial),
    [index, I] = state(0),
    [input, D] = state(""),
    [thinking, R] = state(true),
    [tools, U] = state(true),
    [img, J] = state(""),
    [on, S] = state(true),
    [hot, Z] = state(false),
    [busy, W] = state(false),
    [phase, Y] = state(-1),
    [toast, N] = state(""),
    [system, G] = state("You are a concise local coding assistant."),
    [logs, E] = state(["Radeon adapter 0 detected · gfx1201", "Mock API ready · loopback only"]),
    [sampler, V] = state({ Temperature: 0.6, "Top P": 0.95, "Top K": 40, "Max output": 2048, Seed: 42 }),
    [bench, Q] = state([]),
    [loaded, O] = state(JSON.stringify(defaults));
  const ref = useRef(),
    file = useRef(),
    end = useRef(),
    notice = useRef(),
    timer = useRef(),
    m = models[c.m],
    p = plan(c),
    gpu = gpus[c.gpu],
    chat = chats[index],
    dirty = loaded !== JSON.stringify(c),
    bad = p.left < 0 || hot || p.shortfall > 0,
    loading = phase >= 0,
    win = c.os === "Windows 11",
    limit = c.ctx * 1024,
    show = (v) => {
      N(v);
      clearTimeout(notice.current);
      notice.current = setTimeout(() => N(""), 2200);
    },
    log = (v) => E((a) => [new Date().toLocaleTimeString() + "   " + v, ...a].slice(0, 100)),
    update = (o) => {
      if (loading || busy) return show("Stop the active simulation first.");
      config((a) => ({ ...a, ...o }));
      if (o.mm === false || o.m !== undefined) J("");
    };
  const setPage = (v) => {
      P(v);
      M("");
    },
    choose = (i) => {
      if (loading || busy) return show("Finish or stop the simulation first.");
      update({ m: i, ngl: models[i].l, mm: !!models[i].vision });
      M("");
      SR(true);
      T("Hardware");
    },
    copy = async (s) => {
      try {
        await navigator.clipboard.writeText(s);
        show("Copied to clipboard");
      } catch {
        window.prompt("Copy this value:", s);
      }
    },
    toggle = () => {
      S(!on);
      log(on ? "Mock server stopped" : "Mock server started");
    };
  const env =
    c.backend === "ROCm"
      ? [`HIP_VISIBLE_DEVICES=${c.gpu}`, c.override && `HSA_OVERRIDE_GFX_VERSION=${c.override}`].filter(
          Boolean,
        )
      : [];
  const command =
    (win
      ? env.map((e) => `$env:${e.split("=")[0]}='${e.split("=")[1]}'`).join("; ") + (env.length ? "; " : "")
      : env.join(" ") + (env.length ? " " : "")) +
    (win ? "& $env:RF_SERVER" : '"$RF_SERVER"') +
    ` -m "${m.file}" --host 127.0.0.1 --port 8000 --device ${c.backend === "ROCm" ? "ROCm0" : c.backend + c.gpu} -ngl ${c.ngl} -c ${limit * c.slots} -np ${c.slots} -ctk ${c.kv} -ctv ${c.kv} -fa ${c.fa ? "on" : "off"} -b ${c.batch} -ub ${c.ub}` +
    (c.mm ? ' --mmproj "mmproj-' + m.file + '"' : "") +
    (c.extra ? " " + c.extra : "");
  const stages = ["Mapping GGUF", "Allocating KV cache", `Warming ${c.backend} kernels`, "Ready"];
  function load() {
    if (busy || loading) return;
    if (bad) {
      SR(true);
      T("Hardware");
      M("Blocked");
      log("Allocation prevented");
      return;
    }
    Y(0);
    log("Mapping " + m.file);
    let i = 0;
    timer.current = setInterval(() => {
      i++;
      if (i === 3) {
        O(JSON.stringify(c));
        show("Ready · " + m.name);
      }
      if (i === 4) {
        clearInterval(timer.current);
        Y(-1);
        return;
      }
      Y(i);
      log(stages[i]);
    }, 660);
  }
  function stop() {
    clearInterval(timer.current);
    W(false);
    Y(-1);
    log("Simulation stopped");
  }
  function newChat() {
    if (busy) return;
    C((a) => [...a, { name: "New conversation", turns: [], pin: false }]);
    I(chats.length);
    D("");
    J("");
    setPage("Chat");
  }
  function send(retry = false) {
    let q = retry ? chat.turns.at(-1)?.q : input.trim();
    if (!q || busy || loading) return;
    if (bad || dirty) return load();
    if (!on) return show("Start the local server first");
    const a = `**${m.name}** is using ${c.backend} on the ${gpu[0]}. This is a simulated reply.\n\nAt ${c.ctx}K with \`${c.kv}\`, the cache needs **${fmt(p.kv)} GiB**. You have ${fmt(p.left)} GiB left after reserving ${c.guard} GiB for the desktop.`;
    let row = {
      q,
      a: "",
      img: retry ? chat.turns.at(-1)?.img : img,
      thought: thinking ? "Check the selected cache format, slots and desktop reserve." : null,
      tool: tools,
      rate: +((174 * c.ngl) / m.l + 4).toFixed(1),
      pref: 1532,
      ttft: 210,
      tokens: Math.min(limit, Math.ceil((q.length + a.length) / 4) + 45),
      limit,
      model: m.name,
    };
    let prior = retry ? chat.turns.slice(0, -1) : chat.turns;
    const write = (v) =>
      C((old) =>
        old.map((x, i) =>
          i === index
            ? { ...x, name: x.turns.length ? x.name : q.slice(0, 40), turns: [...prior, { ...row, a: v }] }
            : x,
        ),
      );
    write("");
    W(true);
    D("");
    J("");
    let n = 0;
    log("Simulated generation · " + m.name);
    timer.current = setInterval(() => {
      n += 4;
      write(a.slice(0, n));
      if (n >= a.length) {
        clearInterval(timer.current);
        W(false);
        log("Reply complete");
      }
    }, 42);
  }
  effect(() => {
    if (busy) end.current?.scrollIntoView({ block: "nearest" });
  }, [chat, busy]);
  effect(() => {
    function key(e) {
      if (!(e.ctrlKey || e.metaKey)) return;
      let k = e.key.toLowerCase();
      if (["k", "i", "b"].includes(k)) {
        e.preventDefault();
        if (k === "k") M("Switch model");
        if (k === "i") SR((v) => !v);
        if (k === "b") SL((v) => !v);
      }
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  const grip = (side) => (
    <div
      className="grip"
      role="separator"
      aria-label={side ? "Library width" : "Inspector width"}
      aria-orientation="vertical"
      tabIndex={0}
      aria-valuenow={side ? left : right}
      aria-valuemin={side ? 240 : 300}
      aria-valuemax={side ? 280 : 340}
      onKeyDown={(e) => {
        if (["ArrowRight", "ArrowLeft"].includes(e.key)) {
          let n = e.key === "ArrowRight" ? 8 : -8;
          side ? A(Math.min(280, Math.max(240, left + n))) : B(Math.min(340, Math.max(300, right - n)));
        }
      }}
      onPointerDown={(e) => e.target.setPointerCapture(e.pointerId)}
      onPointerMove={(e) => {
        if (e.target.hasPointerCapture(e.pointerId))
          side
            ? A(Math.min(280, Math.max(240, e.clientX)))
            : B(Math.min(340, Math.max(300, Math.max(1180, innerWidth) - e.clientX)));
      }}
    />
  );
  const list = models.map((v, i) => {
    let [color, status] = fit(c, i);
    return (v.name + v.file + v.active).toLowerCase().includes(search.toLowerCase()) &&
      (filter === "All" || filter === status) ? (
      <button
        key={i}
        className={"model " + (i === c.m ? "selected" : "")}
        onClick={() => choose(i)}
        title={v.file + " · " + status}
      >
        <span className="between w-full">
          <b className="font-semibold">{v.name}</b>
          <span className="mono muted">{v.gb} GiB</span>
        </span>
        <span className="row">
          <span className="chip mono">{v.q}</span>
          <span className="chip">{v.active}</span>
          {!!v.vision && <Image size={14} aria-label="Vision available" />}
        </span>
        <small>{engineName(v)}</small>
        <span className={"row fit " + color}>
          <i className="dot" />
          {status}
        </span>
      </button>
    ) : null;
  });
  const searchbox = (
    <div className="stack">
      <label className="row box px-2">
        <Search size={14} />
        <input
          aria-label="Search models and chats"
          className="w-full !border-none"
          placeholder="Search models and chats"
          value={search}
          onChange={(e) => F(e.target.value)}
        />
        {search && <Btn label="Clear search" icon={X} onClick={() => F("")} />}
      </label>
      <div className="between">
        <h2>Local models</h2>
        <select
          aria-label="Filter compatibility"
          className="tiny"
          value={filter}
          onChange={(e) => H(e.target.value)}
        >
          {["All", "Fits in VRAM", "Partial offload", "Exceeds VRAM"].map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
      </div>
    </div>
  );
  const capacity = (
    <div className="section stack">
      <div className="between">
        <h2>{c.virtual ? "VRAM · RF Memory" : "VRAM plan"}</h2>
        <output>
          {fmt(p.used)} / {p.cap} GiB
        </output>
      </div>
      <div className="bar" aria-label={`VRAM budget ${fmt(p.left)} GiB free after reserve`}>
        {[
          [p.weights, "var(--brand)"],
          [p.kv, "var(--blue)"],
          [p.mm, "var(--violet)"],
          [p.scratch, "var(--dim)"],
        ].map(([n, col], i) => (
          <span key={i} style={{ width: (n / p.cap) * 100 + "%", background: col }} />
        ))}
        <span className="guard" style={{ width: (c.guard / p.cap) * 100 + "%" }} />
      </div>
      <div className="grid grid-cols-2 gap-x-4 gap-y-2 tiny">
        {[
          ["Weights", p.weights, "var(--brand)"],
          ["KV cache", p.kv, "var(--blue)"],
          ["Vision", p.mm, "var(--violet)"],
          ["Workspace", p.scratch, "var(--dim)"],
        ].map(([k, n, col]) => (
          <span key={k} className="between">
            <span className="row muted">
              <i style={{ background: col, width: 8, height: 8, borderRadius: 2 }} />
              {k}
            </span>
            <output>{fmt(n)}</output>
          </span>
        ))}
      </div>
      <div className={"row tiny " + (bad ? "red" : p.left < 0.6 ? "amber" : "green")} role="status">
        {bad || p.left < 0.6 ? <TriangleAlert size={15} /> : <Check size={15} />}
        {hot
          ? "Thermal stop · 101 °C"
          : p.shortfall > 0
            ? `${fmt(p.shortfall)} GiB more cache storage needed`
            : p.left < 0
              ? `${fmt(-p.left)} GiB over safe limit`
              : `${p.left < 0.6 ? "Low margin · " : ""}${fmt(p.left)} GiB after ${c.guard} GiB guard`}
      </div>
    </div>
  );
  const controls = (
    <>
      <Range
        label="Context per slot"
        min={0}
        max={7}
        value={KB.indexOf(c.ctx)}
        display={c.ctx + "K"}
        change={(v) => update({ ctx: KB[v] })}
      />
      <div className="between">
        KV cache
        <Tabs items={["f16", "q8_0", "q4_0"]} val={c.kv} set={(kv) => update({ kv })} />
      </div>
    </>
  );
  const recover = (
    <div className="flex flex-wrap gap-1 tiny">
      {p.shortfall > 0 && (
        <button className="pill" onClick={() => update({ hostLimit: 64 })}>
          Raise host budget to 64 GiB
        </button>
      )}
      {!c.virtual && c.ctx >= 16 && (
        <button className="pill" onClick={() => update({ virtual: true, work: 8, slots: 1 })}>
          Use RF Memory · 8K
        </button>
      )}
      {hot ? (
        <button className="pill" onClick={() => Z(false)}>
          End thermal preview
        </button>
      ) : (
        <>
          {c.kv === "f16" && (
            <button className="pill" onClick={() => update({ kv: "q8_0" })}>
              Drop KV to q8_0
            </button>
          )}
          {c.ctx > 2 && (
            <button className="pill" onClick={() => update({ ctx: c.ctx / 2 })}>
              Reduce context
            </button>
          )}
          {c.ngl > 0 && (
            <button className="pill" onClick={() => update({ ngl: Math.max(0, c.ngl - 4) })}>
              Offload 4 layers to RAM
            </button>
          )}
          <button
            className="pill"
            onClick={() =>
              update({ virtual: false, kv: "q4_0", slots: 1, ctx: 32, ngl: Math.min(m.l, Math.floor((m.l * 9) / m.gb)) })
            }
          >
            Safe 32K plan
          </button>
        </>
      )}
    </div>
  );
  const virtualPlan = (
    <div className="section stack">
      <div className="between">
        <h2 className="row">
          <Database size={15} /> RF Memory
        </h2>
        <Switch label="Virtualize KV" value={c.virtual} set={(virtual) => update({ virtual, slots: 1, disk: 0 })} />
      </div>
      {c.virtual ? (
        <>
          <div className="box p-3 stack">
            <div className="between">
              <small>Estimated GPU savings</small>
              <strong className="green mono">{fmt(p.full - p.kv)} GiB</strong>
            </div>
            <div className="bar">
              <span style={{ background: "var(--blue)", width: (100 * p.active) / c.ctx + "%" }} />
            </div>
            <small>
              {p.active}K active of {c.ctx}K · includes up to 512 generation tokens per slot
            </small>
          </div>
          <div className="between">
            GPU budget
            <Tabs
              items={["2K", "4K", "8K", "16K"]}
              val={c.work + "K"}
              set={(v) => update({ work: parseInt(v) })}
            />
          </div>
          <Range
            label="RAM cache limit"
            value={c.hostLimit}
            min={1}
            max={64}
            display={c.hostLimit + " GiB"}
            change={(hostLimit) => update({ hostLimit })}
          />
          <Switch
            label="Simulate 32 GiB SSD tier"
            value={!!c.disk}
            set={(v) => update({ disk: v ? 32 : 0 })}
          />
          <div className="between">
            RAM history <output>{fmt(Math.min(c.hostLimit, p.history))} GiB</output>
          </div>
          <div className="between">
            SSD history <output>{fmt(Math.min(c.disk, p.spill))} GiB</output>
          </div>
          <small>
            Full history estimated at the selected KV precision. Actual layer formats and retrieval overhead
            vary. Simulation only; no files written.
          </small>
        </>
      ) : (
        <small>Limit GPU cache growth by keeping the full history in host memory.</small>
      )}
    </div>
  );
  const action = (
    <button
      className={"w-full " + (dirty && !bad ? "primary" : "pill")}
      disabled={busy}
      onClick={loading ? stop : load}
    >
      {loading
        ? "Cancel load"
        : bad
          ? "Review blocked allocation"
          : dirty
            ? "Apply & load model"
            : "Reload model"}
    </button>
  );
  const switcher = (
    <select aria-label="Compute adapter" value={c.gpu} onChange={(e) => update({ gpu: +e.target.value })}>
      {gpus.map(([name], i) => (
        <option key={i} value={i} disabled={i === 2}>
          {i} · {name}
          {i === 2 ? " · Display only" : ""}
        </option>
      ))}
    </select>
  );
  return (
    <div id="app" className={light ? "light" : ""}>
      <header>
        <button onClick={() => M("Setup")} title="First-run setup" aria-label="First-run setup">
          {logo}
          <b className="optional text-sm tracking-tight">Radeon Foundry</b>
        </button>
        <nav className="row !gap-0 muted">
          {["Chat", "Models", "Benchmarks", "Server / Logs"].map((x, i) => {
            const Icon = [MessageSquare, Layers, ChartNoAxesCombined, Terminal][i];
            return (
              <button key={x} className={x === page ? "on" : ""} onClick={() => setPage(x)}>
                <Icon size={14} />
                {x}
              </button>
            );
          })}
        </nav>
        <div className="flex-1" />
        <button className="pill" onClick={() => M("Switch model")}>
          <i className={"dot " + (bad ? "red" : dirty ? "amber" : "green")} />
          {m.name}
          <ChevronDown size={14} />
        </button>
        <select
          aria-label="Inference backend"
          title="ROCm: native HIP. Vulkan: portable fallback. DirectML: Windows preview only."
          value={c.backend}
          onChange={(e) => update({ backend: e.target.value })}
        >
          <option>ROCm</option>
          <option>Vulkan</option>
          <option disabled={!win}>DirectML</option>
        </select>
        <button
          className="pill"
          title={"Route compute · HIP_VISIBLE_DEVICES=" + c.gpu}
          onClick={() => M("GPU routing")}
        >
          <Cpu size={14} />
          GPU {c.gpu}
          <ChevronDown size={13} />
        </button>
        <div className="row !gap-0">
          <button
            title={endpoint + " · Copy URL"}
            className={on ? "green" : "muted"}
            onClick={() => copy(endpoint)}
          >
            <i className="dot" />
            {on ? "API :8000" : "API off"}
            <Copy size={12} />
          </button>
          <Btn icon={Power} label={on ? "Stop server" : "Start server"} onClick={toggle} disabled={busy} />
        </div>
        <Btn icon={light ? Moon : Sun} label="Toggle theme" onClick={() => L(!light)} />
      </header>
      <div className="flex flex-1 min-h-0">
        {showL && (
          <>
            <aside className="flex flex-col min-h-0" style={{ width: left }}>
              <div className="section stack !pb-2">
                <button className="primary !min-h-8" onClick={newChat} disabled={busy}>
                  <Plus size={16} />
                  New chat
                </button>
                {searchbox}
              </div>
              <div className="overflow-auto px-2 py-1" style={{ maxHeight: "47%" }}>
                {list.some(Boolean) ? list : <p className="muted p-2">No matching models.</p>}
              </div>
              <div
                className="overflow-auto flex-1 px-3 py-2"
                style={{ borderTop: "1px solid var(--border)" }}
              >
                {[true, false].map((pin) => (
                  <div key={String(pin)}>
                    <small className="block px-2 py-2 font-semibold">{pin ? "Pinned" : "Recent chats"}</small>
                    {chats.map(
                      (x, i) =>
                        x.pin === pin &&
                        x.name.toLowerCase().includes(search.toLowerCase()) && (
                          <div key={i} className={"history between " + (index === i ? "active" : "muted")}>
                            <button
                              disabled={busy}
                              onClick={() => {
                                I(i);
                                setPage("Chat");
                                J("");
                                D("");
                              }}
                            >
                              <MessageSquare size={13} />
                              <span className="truncate">{x.name}</span>
                            </button>
                            <Btn
                              icon={Pin}
                              label={pin ? "Unpin" : "Pin"}
                              className={pin ? "red" : ""}
                              onClick={() => C(chats.map((y) => (x === y ? { ...y, pin: !pin } : y)))}
                            />
                          </div>
                        ),
                    )}
                  </div>
                ))}
              </div>
              <button className="muted m-3 !justify-start" onClick={() => M("Setup")}>
                <Settings2 size={16} />
                Hardware setup
              </button>
            </aside>
            {grip(true)}
          </>
        )}
        <main className="flex flex-col min-w-0 flex-1">
          <div className="between topic shrink-0">
            <div className="row min-w-0">
              <Btn icon={PanelLeft} label="Toggle library · Ctrl+B" onClick={() => SL(!showL)} />
              <h2 className="truncate">{page === "Chat" ? chat.name : page}</h2>
            </div>
            <div className="row muted">
              <button className={"tiny " + (bad ? "red" : dirty ? "amber" : "")} onClick={() => SR(true)}>
                {bad ? "⚠ Blocked" : dirty ? "Plan changed" : `${c.ctx}K · ${c.kv}`} · {fmt(p.used)} GiB
              </button>
              <Btn icon={PanelRight} label="Toggle inspector · Ctrl+I" onClick={() => SR(!showR)} />
            </div>
          </div>
          {loading && (
            <div className="section panel flex gap-3 flex-wrap tiny" role="status">
              {stages.map((x, i) => (
                <span key={x} className={phase > i ? "green" : phase === i ? "text" : "muted"}>
                  {phase > i ? "✓" : i + 1} {x}
                </span>
              ))}
              <button onClick={stop}>Cancel</button>
            </div>
          )}
          {page === "Chat" ? (
            <>
              <div className="flex-1 overflow-auto">
                <div className="read py-6">
                  {!chat.turns.length && (
                    <div className="stack py-10">
                      <h1>Start a local conversation</h1>
                      <p className="muted">
                        {m.name} · {engineName(m)} · {c.backend} · GPU {c.gpu} · Simulated responses
                      </p>
                      <button className="pill" onClick={() => D(intro)}>
                        Explore my context budget
                      </button>
                      <button onClick={() => M("Setup")}>Review detected hardware</button>
                    </div>
                  )}
                  {chat.turns.map((r, i) => (
                    <article key={i} className="mb-6">
                      <div className="row">
                        <div className="chip !p-1">
                          <Monitor size={16} />
                        </div>
                        <h2>You</h2>
                      </div>
                      <div className="message my-3">
                        {r.q}
                        {r.img && <img alt="User attachment" src={r.img} className="max-h-24 mt-2 rounded" />}
                      </div>
                      <div className="row mt-6 mb-3">
                        {logo}
                        <h2>{r.model}</h2>
                        <span className="chip">Local</span>
                        <div className="flex-1" />
                        <Btn label="Copy answer" icon={Copy} onClick={() => copy(r.a)} />
                      </div>
                      {r.thought && (
                        <details className="mb-2">
                          <summary>Reasoning summary · simulated</summary>
                          <p className="muted p-2">{r.thought}</p>
                        </details>
                      )}
                      {r.tool && (
                        <details className="box py-2 px-3 my-2">
                          <summary>
                            <Wrench size={13} className="inline mx-1" /> inspect_vram(){" "}
                            <span className="green float-right">✓ Completed</span>
                          </summary>
                          <p className="muted mt-2">
                            Mock tool · Read GPU memory budget and KV shape. No hardware command executed.
                          </p>
                        </details>
                      )}
                      <div className="message">
                        <Markdown s={r.a} copy={copy} />
                      </div>
                      {busy && i === chat.turns.length - 1 ? (
                        <small>Generating…</small>
                      ) : (
                        <div className="ribbon mt-4">
                          <span>
                            <Zap size={13} />
                            Prefill {r.pref} tok/s
                          </span>
                          <span className="green">
                            <Gauge size={14} />
                            Decode {r.rate} tok/s
                          </span>
                          <span>TTFT {r.ttft} ms</span>
                          <span>
                            {r.tokens} / {r.limit / 1024}K · {((r.tokens / r.limit) * 100).toFixed(1)}%
                          </span>
                        </div>
                      )}
                    </article>
                  ))}
                  <div ref={end} />
                </div>
              </div>
              <div className="read !pb-4">
                <div className="composer">
                  {img && (
                    <button onClick={() => J("")}>
                      <FileImage size={15} />
                      Remove image ×
                    </button>
                  )}
                  <textarea
                    aria-label="Message"
                    ref={ref}
                    rows={2}
                    className="text-[15px]"
                    value={input}
                    onChange={(e) => D(e.target.value)}
                    placeholder={`Message ${m.name}…`}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                        e.preventDefault();
                        send();
                      }
                    }}
                  />
                  <div className="between tiny muted">
                    <div className="row !gap-1">
                      <input
                        ref={file}
                        hidden
                        type="file"
                        accept="image/png,image/jpeg,image/webp"
                        onChange={(e) => {
                          const f = e.target.files[0];
                          if (f) J(URL.createObjectURL(f));
                          e.target.value = "";
                        }}
                      />
                      <span title={c.mm ? "Attach image" : "Enable a compatible mmproj in Engine"}>
                        <Btn
                          icon={Image}
                          label="Attach image"
                          disabled={!c.mm}
                          onClick={() => file.current.click()}
                        />
                      </span>
                      <button
                        className={thinking ? "tag" : ""}
                        aria-pressed={thinking}
                        onClick={() => R(!thinking)}
                      >
                        <Brain size={15} />
                        Reasoning
                      </button>
                      <button className={tools ? "tag" : ""} aria-pressed={tools} onClick={() => U(!tools)}>
                        <Wrench size={14} />
                        Tools
                      </button>
                      <Btn
                        icon={SlidersHorizontal}
                        label="System prompt"
                        onClick={() => M("System prompt")}
                      />
                    </div>
                    <div className="row !gap-1">
                      {busy ? (
                        <button onClick={stop}>
                          <Square size={12} />
                          Stop
                        </button>
                      ) : (
                        chat.turns.length > 0 && (
                          <Btn label="Regenerate" icon={RefreshCw} onClick={() => send(true)} />
                        )
                      )}
                      <Btn
                        label={dirty ? "Load plan before sending" : "Send"}
                        className="primary !h-8"
                        disabled={busy || loading || !input.trim()}
                        icon={ArrowUp}
                        onClick={() => send()}
                      />
                    </div>
                  </div>
                </div>
              </div>
            </>
          ) : (
            <div className="overflow-auto p-6 stack">
              {page === "Models" ? (
                <>
                  {searchbox}
                  <small>Estimated fit at full offload · mock GGUF library</small>
                  {models.map(
                    (v, i) =>
                      list[i] && (
                        <div className="box p-3" key={v.file}>
                          {list[i]}
                          <p className="mono muted p-2 break-all">
                            {v.file} · {v.l} layers
                          </p>
                        </div>
                      ),
                  )}
                </>
              ) : page === "Benchmarks" ? (
                <>
                  <h1>Decode comparison</h1>
                  <p className="muted">
                    Simulated estimates · 512 output tokens · one request · no GPU workload
                  </p>
                  <button
                    className="primary"
                    disabled={bad || busy || loading}
                    onClick={() =>
                      Q([
                        {
                          label: m.name + " · " + c.backend + " · " + c.ctx + "K · " + c.kv,
                          rate: (
                            (((c.ngl / m.l) * 160 + 6) *
                              (c.fa ? 1.04 : 1) *
                              (c.backend === "ROCm" ? 1 : 0.82)) /
                            (1 + c.ctx / 1024)
                          ).toFixed(1),
                        },
                        ...bench,
                      ])
                    }
                  >
                    Simulate benchmark
                  </button>
                  {bench.map((b, i) => (
                    <div key={i} className="data">
                      <div className="between">
                        {b.label}
                        <output>{b.rate} tok/s</output>
                      </div>
                      <div
                        className="h-2 rounded mt-2"
                        style={{ background: "var(--brand)", width: b.rate / 2 + "%" }}
                      />
                    </div>
                  ))}
                  {bench.length > 0 && <button onClick={() => Q([])}>Clear results</button>}
                </>
              ) : (
                <>
                  <h1>Local server</h1>
                  <div className="box p-4 stack">
                    <div className="between">
                      <output>{endpoint}</output>
                      <Btn icon={Copy} label="Copy endpoint" onClick={() => copy(endpoint)} />
                    </div>
                    <button className="pill" onClick={toggle} disabled={busy}>
                      {on ? "Stop server" : "Start server"}
                    </button>
                    <small>Loopback simulation only · no socket opened</small>
                  </div>
                  <h2>Session log</h2>
                  {logs.map((x, i) => (
                    <div className="data mono" key={i}>
                      {x}
                    </div>
                  ))}
                </>
              )}
            </div>
          )}
        </main>
        {showR && (
          <>
            {grip(false)}
            <aside style={{ width: right }} className="flex flex-col min-h-0 tiny">
              <div className="p-3">
                <Tabs items={["Hardware", "Engine", "Sampler"]} val={tab} set={T} />
              </div>
              {tab !== "Sampler" && <div className="shrink-0">{capacity}</div>}
              <div className="overflow-auto flex-1">
                {bad && <div className="section">{recover}</div>}
                {tab === "Hardware" ? (
                  <>
                    <div className="section stack">
                      <div className="between">
                        <h2>Compute adapter</h2>
                        <button className="pill" onClick={() => M("GPU routing")}>
                          GPU {c.gpu}
                          <ChevronDown size={14} />
                        </button>
                      </div>
                      <div className="row">
                        <Cpu size={24} className="red" />
                        <div>
                          <b>AMD Radeon {gpu[0]}</b>
                          <div className="mono muted mt-1">
                            {gpu[1]} · PCIe {gpu[3]}
                          </div>
                        </div>
                      </div>
                      <small className="row">
                        <Monitor size={14} />
                        GPU 2 · Display only · Bypassed
                      </small>
                    </div>
                    <div className="section stack">
                      {controls}
                      <Range
                        label="OS / compositor guard"
                        min={0.5}
                        max={4}
                        step={0.1}
                        value={c.guard}
                        display={c.guard + " GiB"}
                        change={(guard) => update({ guard })}
                      />
                    </div>
                    {virtualPlan}
                    <Stats hot={hot} busy={busy || loading} host={p.host} />
                  </>
                ) : tab === "Engine" ? (
                  <>
                    <div className="section stack">
                      <Range
                        label="GPU layers · -ngl"
                        value={c.ngl}
                        max={m.l}
                        min={0}
                        display={`${c.ngl} / ${m.l}`}
                        change={(ngl) => update({ ngl })}
                      />
                      {controls}
                      <Switch label="Flash attention" value={c.fa} set={(fa) => update({ fa })} />
                      {!!m.vision && (
                        <Switch label="Vision projector · mmproj" value={c.mm} set={(mm) => update({ mm })} />
                      )}
                      {[
                        ["batch", "Batch"],
                        ["ub", "Microbatch"],
                        ["slots", "Parallel slots"],
                      ].map(([k, v]) => (
                        <label className="between" key={k}>
                          {v}
                          <select
                            value={c[k]}
                            disabled={c.virtual && k === 'slots'}
                            title={c.virtual && k === 'slots' ? 'This RF Memory preview uses one sequence.' : v}
                            onChange={(e) => {
                              let n = +e.target.value;
                              update({ [k]: n, ...(k === "batch" ? { ub: Math.min(n, c.ub) } : {}) });
                            }}
                          >
                            {(k === "slots"
                              ? [1, 2, 3, 4]
                              : [64, 128, 256, 512, 1024, 2048].filter((n) => k !== "ub" || n <= c.batch)
                            ).map((n) => (
                              <option key={n}>{n}</option>
                            ))}
                          </select>
                        </label>
                      ))}
                    </div>
                    {virtualPlan}
                    <div className="section stack">
                      <details>
                        <summary>Advanced AMD flags</summary>
                        <div className="stack mt-3">
                          <label className="stack">HIP_VISIBLE_DEVICES{switcher}</label>
                          <label className="stack">
                            HSA_OVERRIDE_GFX_VERSION
                            <input
                              disabled={c.backend !== "ROCm"}
                              placeholder="Auto · leave unset"
                              value={c.override}
                              onChange={(e) => update({ override: e.target.value.replace(/[^0-9.]/g, "") })}
                            />
                          </label>
                          <label className="stack">
                            Additional CLI flags
                            <input
                              placeholder="--threads 8"
                              value={c.extra}
                              onChange={(e) => update({ extra: e.target.value })}
                            />
                          </label>
                          <small>Extra flags are preview-only and excluded from memory estimates.</small>
                        </div>
                      </details>
                      <div className="between">
                        <h2>Launch preview</h2>
                        {!c.virtual && c.backend !== "DirectML" && (
                          <Btn label="Copy command" icon={Copy} onClick={() => copy(command)} />
                        )}
                      </div>
                      <pre className="box p-3 whitespace-pre-wrap break-all">
                        {c.virtual
                          ? "RF Memory plan only · requires a compatible patched worker. No stock command available."
                          : c.backend === "DirectML"
                            ? "DirectML needs a separate Windows runtime. No launch command available."
                            : command}
                      </pre>
                      <small>
                        Set RF_SERVER to your server executable. Verify the example device aliases and filenames before use.
                      </small>
                    </div>
                  </>
                ) : (
                  <div className="section stack">
                    <h2>Generation settings</h2>
                    {Object.entries(sampler).map(([label, value], i) => (
                      <Range
                        key={label}
                        label={label}
                        min={[0, 0, 1, 128, 0][i]}
                        max={[2, 1, 100, 8192, 999][i]}
                        step={[0.05, 0.01, 1, 128, 1][i]}
                        value={value}
                        change={(v) => V({ ...sampler, [label]: v })}
                      />
                    ))}
                    <small>Preview values only. Responses are scripted.</small>
                    <button className="pill" onClick={() => M("System prompt")}>
                      Edit system prompt
                    </button>
                  </div>
                )}
              </div>
              <div className="p-3">{action}</div>
            </aside>
          </>
        )}
      </div>
      <footer className="between">
        <div className="row">
          <button onClick={() => M("Setup")}>
            <Monitor size={13} />
            {c.os}
          </button>
          <span className="sep" />
          {gpu[0]} · {gpu[1]}
          <span className="sep" /> {c.backend} · {on ? "Server ready" : "Server stopped"}
        </div>
        <div className="row">
          <Credits copy={copy} />
          <span>Ctrl K · Models</span>
          <span>Ctrl I · Inspector</span>
          <span className="sep" />
          <button className="amber" onClick={() => M("Setup")}>
            Simulated hardware
          </button>
        </div>
      </footer>
      {modal && (
        <Modal title={modal} close={() => M("")}>
          {modal === "Switch model" ? (
            <>
              <input
                autoFocus
                placeholder="Find a model"
                aria-label="Find a model"
                value={search}
                onChange={(e) => F(e.target.value)}
              />
              <div className="overflow-auto max-h-[60vh]">
                {models.map(
                  (v, i) =>
                    v.name.toLowerCase().includes(search.toLowerCase()) && (
                      <button key={i} className="between w-full data" onClick={() => choose(i)}>
                        {v.name}
                        <small>
                          {v.q} · {fit(c, i)[1]}
                        </small>
                      </button>
                    ),
                )}
              </div>
            </>
          ) : modal === "System prompt" ? (
            <>
              <textarea className="box p-3" value={system} rows={5} onChange={(e) => G(e.target.value)} />
              <button className="primary" onClick={() => M("")}>
                Done
              </button>
            </>
          ) : modal === "Blocked" ? (
            <>
              <p>Loading is paused to protect the desktop.</p>
              {capacity}
              {recover}
              <button
                className="primary"
                disabled={bad}
                onClick={() => {
                  M("");
                  load();
                }}
              >
                Retry load
              </button>
            </>
          ) : (
            <>
              <Tabs
                items={["Linux", "Windows 11"]}
                val={c.os}
                set={(os) =>
                  update({ os, ...(os === "Linux" && c.backend === "DirectML" ? { backend: "ROCm" } : {}) })
                }
              />
              <h2>Detected Radeon adapters · simulation</h2>
              {gpus.map(([name, arch, size], i) => (
                <button
                  key={name}
                  disabled={i === 2}
                  className={"between pill !h-10 " + (i === c.gpu ? "chosen" : "")}
                  onClick={() => update({ gpu: i })}
                >
                  GPU {i} · {name}
                  <small>
                    {arch} · {size ? size + " GiB" : "Display only"} {i === c.gpu ? "✓" : ""}
                  </small>
                </button>
              ))}
              <p className="green">✓ ROCm native ready · ✓ Vulkan fallback ready</p>
              <p className="muted">
                DirectML · {win ? "Windows simulation" : "Windows 11 only"} · The display adapter is excluded
                from compute.
              </p>
              <Switch
                label="Preview thermal limit"
                value={hot}
                set={(v) => {
                  if (v) stop();
                  Z(v);
                }}
              />
              <h2>First run · choose a recommended plan</h2>
              {[0, 1].map((i) => (
                <button
                  className="pill"
                  key={i}
                  onClick={() => {
                    update({
                      m: i,
                      ctx: 32,
                      ngl: models[i].l - 4,
                      mm: true,
                      guard: 1.5,
                      kv: "q8_0",
                      slots: 1,
                      fa: true,
                      batch: 512,
                      ub: 128,
                    });
                    M("");
                    newChat();
                  }}
                >
                  {models[i].name} · 32K · 4 layers in RAM
                </button>
              ))}
              <button className="primary" onClick={() => M("")}>
                Done
              </button>
            </>
          )}
        </Modal>
      )}
      {toast && (
        <div
          className="fixed bottom-10 left-1/2 -translate-x-1/2 panel bordered p-3 rounded-lg shadow-xl"
          role="status"
        >
          {toast}
        </div>
      )}
    </div>
  );
}
import Desktop from './desktop.jsx';
createRoot(document.getElementById("root")).render(
  __DESKTOP__ ? (
    window.foundry ? <Desktop {...{Markdown,Tabs,Range}} /> : <p>Desktop connection unavailable. Restart Design Lab.</p>
  ) : <App />
);
