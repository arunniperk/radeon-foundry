import React, { useEffect, useRef, useState } from "react";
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

export default function Desktop({ Markdown, Tabs, Range }) {
  const [data, setData] = useState({}),
    [offline, setOffline] = useState("Connecting…"),
    [error, setError] = useState("");
  const [id, select] = useState(""),
    [sizes, setSizes] = useState({}),
    [history, setHistory] = useState({}),
    [inputs, setInputs] = useState({});
  const [busy, setBusy] = useState(""),
    [temp, setTemp] = useState(0.2),
    [limit, setLimit] = useState(2048),
    [light, theme] = useState(false),
    [log, showLog] = useState(false);
  const [copied, notify] = useState(false),
    [samples, setSamples] = useState([]);
  const stream = useRef(null),
    frame = useRef(null),
    end = useRef(null),
    follow = useRef(true),
    timer = useRef(null);
  const { models = [], monitor: m = {}, gpu: g = {} } = data;
  const chosen = models.find((x) => x.id === id),
    active = models.find((x) => x.id === m.active);
  const rows = history[id] || [],
    input = inputs[id] || "",
    size = sizes[id] || Math.round((m.contexts?.[id] || 32768) / 1024) + "K";
  const ready = !!chosen && !offline && !busy,
    loaded =
      id === m.active && Math.round(m.contexts?.[id] / 1024) === parseInt(size);
  const rates = m.rows || [],
    recent = rates.find((x) => x.model === id && x.rate);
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
    setHistory((h) => ({
      ...h,
      [turn.id]: [
        ...turn.before,
        { role: "assistant", content: turn.text, reasoning: turn.reasoning },
      ],
    }));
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
  }, [rows, id, log]);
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
    await api.load(id, parseInt(size));
  }
  function submit() {
    if (!input.trim() || !ready) return;
    action(loaded ? "Generating" : "Loading model", async () => {
      if (!loaded) await load();
      setBusy("Generating");
      follow.current = true;
      const t = {
        id,
        before: [...rows, { role: "user", content: input.trim() }],
        text: "",
        reasoning: "",
      };
      stream.current = t;
      replace(t);
      setInputs((v) => ({ ...v, [id]: "" }));
      try {
        await api.chat({
          model: id,
          messages: t.before
            .filter((x) => x.content)
            .map(({ role, content }) => ({ role, content })),
          temperature: temp,
          max_tokens: limit,
        });
        if (!t.text && !t.reasoning) throw Error("No reply received.");
      } catch (e) {
        if (!t.text && !t.reasoning) {
          setHistory((h) => ({ ...h, [id]: rows }));
          setInputs((v) => ({ ...v, [id]: input }));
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
        <span className="muted mr-5">Design Lab · 0.4</span>
        <nav className="row">
          {["Chat", "Activity"].map((name, i) => (
            <button
              key={name}
              className={+log === i ? "on" : "muted"}
              onClick={() => showLog(!!i)}
            >
              {i ? <Activity size={15} /> : <MessageSquare size={15} />}
              {name}
            </button>
          ))}
        </nav>
        <span className={"ml-auto row " + (offline ? "amber" : "green")}>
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
          <div>
            {models.map((x) => (
              <button
                disabled={!!busy}
                key={x.id}
                className={"model " + (id === x.id ? "selected" : "")}
                onClick={() => {
                  select(x.id);
                  showLog(false);
                  setError("");
                  follow.current = true;
                }}
              >
                <span className="between w-full">
                  {x.name}
                  {x.id === m.active && <i className="dot green" />}
                </span>
                <small>
                  {Math.round(m.contexts[x.id] / 1024)}K ·{" "}
                  {x.id === m.active
                    ? "Loaded"
                    : history[x.id]?.length
                      ? `${history[x.id].length / 2} turns`
                      : "Available"}
                </small>
              </button>
            ))}
          </div>
          <div className="stack mt-auto p-2">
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
            <button
              className="primary h-9"
              disabled={!ready || loaded}
              onClick={() => action("Loading model", load)}
            >
              {loaded ? <Check size={16} /> : <Play size={15} />}
              {loaded
                ? "Loaded"
                : active
                  ? "Switch model / context"
                  : "Load model"}
            </button>
            <button
              disabled={!ready || !active}
              onClick={() => action("Unloading", () => api.unload())}
            >
              <Power size={14} /> Unload active model
            </button>
          </div>
        </aside>
        <main className="flex flex-col min-h-0 min-w-0">
          <div className="between section">
            <h2>
              {log
                ? "Service activity"
                : chosen?.name || "Connecting to Foundry"}
            </h2>
            <button
              disabled={!!busy || log || !rows.length}
              onClick={() => {
                setHistory((h) => ({ ...h, [id]: [] }));
                setError("");
              }}
            >
              <Plus size={15} /> New chat
            </button>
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
                  {e}
                </p>
              ))}
            </div>
          ) : (
            <>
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
                        ? "Ready for a prompt."
                        : `Sending a prompt loads this model at ${size}${active ? " and replaces the active session" : ""}.`}
                    </p>
                    {[
                      "Write a Python function with tests",
                      "Explain a GPU memory bottleneck",
                      "Calculate 14 × 8. Reply with only the number.",
                    ].map((s) => (
                      <button
                        className="box"
                        key={s}
                        onClick={() => setInputs({ ...inputs, [id]: s })}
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
                      <button
                        title="Copy message"
                        onClick={() => copy(r.content || r.reasoning)}
                      >
                        <Copy size={14} />
                      </button>
                    </div>
                    {r.reasoning && (
                      <details className="muted">
                        <summary>
                          Reasoning · {r.reasoning.length} characters
                        </summary>
                        {r.reasoning}
                      </details>
                    )}
                    <Markdown
                      s={r.content || (!r.reasoning ? "…" : "")}
                      copy={copy}
                    />
                  </article>
                ))}
                <div ref={end} />
              </div>
              <div className="p-4">
                <div className="box p-3">
                  <textarea
                    aria-label="Prompt"
                    rows="3"
                    className="w-full bg-transparent p-1 resize-none"
                    placeholder="Ask your local model…"
                    value={input}
                    onChange={(e) =>
                      setInputs({ ...inputs, [id]: e.target.value })
                    }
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
                        disabled={!ready || !input.trim()}
                        onClick={submit}
                      >
                        Send <ArrowUp size={14} />
                      </button>
                    )}
                  </div>
                </div>
              </div>
            </>
          )}
          {error && (
            <div role="alert" className="red px-5 pb-3 break-words">
              {error}
            </div>
          )}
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
            ].map(([k, v]) => (
              <div className="between" key={k}>
                {k}
                <output>{v}</output>
              </div>
            ))}
          </div>
          <div className="section stack">
            <h2>Generation</h2>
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
        </aside>
      </div>
      <footer className="between">
        <span>{offline || busy || m.current?.state || "Idle"}</span>
        <span>
          {active?.name || "No active model"} · {m.waiting || 0} queued
        </span>
      </footer>
    </div>
  );
}
