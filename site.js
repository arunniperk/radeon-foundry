// Order: slug, name, engine, storage (GiB), desktop, selected v0.2, v0.1, tuning notes.
const models = [
  [
    "qwen4",
    "Qwen4 35B-A3B",
    "Caldera",
    27,
    148.9,
    178.1,
    172.2,
    "Learned expert placement improved adventure decode by 10.9% in paired trials. Short requests slowed by 4.3%.",
  ],
  [
    "inkling",
    "Inkling 2 Mini",
    "rdna4-amd-infer",
    25,
    164.8,
    174.95,
    171.5,
    "The tuned run used greedy DSpark-6. The default server uses sampling with depth 5. Saved prompt state can speed up repeated sessions.",
  ],
  [
    "gemma",
    "Gemma 4 26B-A4B",
    "llama.cpp + HIP overlay",
    14,
    110.35,
    211.01,
    191.44,
    "Adaptive MTP on RDNA Boosts reached 211.01 tokens/s at 8K. The desktop regression used a larger VRAM reserve.",
  ],
  [
    "qwen38",
    "Qwen3.8 Flash Next 122B",
    "Strata HIP",
    107,
    73.8,
    82.75,
    82.3,
    "Expert offloading lets the model share VRAM and system RAM. Document checkpoints helped when only the question changed.",
  ],
  [
    "compact",
    "Mistral 5 Nano 95B",
    "Strata NCX",
    37,
    62.1,
    69.3,
    69.2,
    "The NemoChonk Compact dynamic memory pool reduced warm prompt processing from 4.139 to 2.322 seconds for 3,871 tokens.",
  ],
  [
    "glimmer",
    "Muse Glimmer 1.5 30B",
    "ExLlamaV3 + TabbyAPI",
    16,
    97,
    101.52,
    108.25,
    "The 1,024-token prefill chunk helped long documents. The selected single-request decode run was slower than v0.1.",
  ],
  [
    "bolt",
    "Nemotron 3.5 Bolt REAP50",
    "llama.cpp HIP",
    null,
    62.27,
    95.22,
    null,
    "Default: 60.14 tok/s median across three 8K HIP runs (60.75, 58.11, 60.14). Target only, Flash Attention off, engine defaults for cache and placement. v0.2: LiLiCorr-4 with four CPU expert layers. Desktop check: eight CPU expert layers to stay within the desktop memory limit.",
  ],
];
const el = (id) => document.getElementById(id);
const tabs = [...document.querySelectorAll(".tabs button")];
const picker = el("model");
const clone = el("commands").textContent;
const desktopStats = {
  qwen4: [15490, 123.38],
  inkling: [14987, 123.58],
  gemma: [15716, 93.13],
  qwen38: [15359, 119.8],
  compact: [15801, 115.54],
  glimmer: [15496, 135.67],
  bolt: [15815, 119.26],
};
const rows = models.map(([id, name, engine, size, desktop, tuned, old, note]) => {
  picker.add(new Option(name, id));
  const row = document.createElement("details");
  row.innerHTML = `<summary><strong>${name}</strong><span class="bars" aria-hidden="true"><i></i><i style="width:${tuned / 2.2}%"></i></span><span class="rates"><span></span><b>${tuned.toFixed(2)}</b></span></summary><p>${engine} · ${size ? `~${size} GiB model storage` : "Local weights required"}<br>${note}<br><a href="#setup">Set up ${name} →</a></p>`;
  row.querySelector("a").href = "#setup/" + id;
  const [mem, watts] = desktopStats[id];
  row
    .querySelector("p")
    .insertAdjacentHTML(
      "beforeend",
      ` · <a href="#models/${id}">View profile</a><br>Desktop check: ${mem.toLocaleString("en-US")} MiB peak · ${watts} W mean`,
    );
  return row;
});
el("rows").replaceChildren(...rows);
const original = {
  qwen4: 129.2,
  inkling: 51.1,
  gemma: 108.03,
  qwen38: 78.7,
  compact: 66,
  glimmer: 7.48,
  bolt: 60.14,
};
const current05 = [
  [
    "qwen4",
    "Qwen4 35B-A3B",
    175.02,
    "166.16",
    "26.55",
    "STQ 3-bit",
    "Service recheck below the v0.3 reference. Use Standard for reasoning.",
  ],
  [
    "inkling",
    "Inkling 2 Mini",
    184.35,
    "181.28",
    "12.63",
    "IQ3_XXS",
    "Passed the stability recheck after an earlier slowdown.",
  ],
  [
    "gemma",
    "Gemma 4 26B A4B",
    227.09,
    "226.32",
    "13.68",
    "QAT Q4_0",
    "Standalone trial. Sustained rate uses an optional text worker.",
  ],
  [
    "qwen38",
    "Qwen3.8 Flash Next 122B",
    87.47,
    "81.13 / 77.87",
    "64.20",
    "IQ2_XS",
    "Memory growth warnings in the service rechecks.",
  ],
  [
    "compact",
    "Mistral 5 Nano 95B",
    82.65,
    "83.57",
    "31.78",
    "2.60 bpw",
    "Variable control runs. Interpret small changes with caution.",
  ],
  [
    "glimmer",
    "Muse Glimmer 1.5 30B",
    101.16,
    "96.66",
    "15.22",
    "3.0 bpw",
    "Service rate fell 6.18% over the test.",
  ],
  [
    "cascade",
    "Nemotron Cascade-3 30B A3B",
    124.36,
    "129.22",
    "17.69",
    "IQ4_XS",
    "Optional draft profile. Cascade replaces Bolt and has no v0.3 result.",
  ],
];
const comparisons = [4, 3, 0, 1, 2];
let active = 0;
function compare(mode) {
  active = mode;
  for (const o of el("sort").options) if (["memory", "power"].includes(o.value)) o.disabled = mode === 4;
  if (el("sort").selectedOptions[0].disabled) el("sort").value = "index";
  tabs.forEach((button, index) => button.setAttribute("aria-pressed", String(comparisons[index] === mode)));
  const labels =
    mode === 4
      ? ["v0.3", "v0.5"]
      : mode === 3
        ? ["v0.3", "v0.4"]
        : mode === 0
          ? ["Desktop", "Experiment"]
          : [mode === 2 ? "v0.1" : "Default", "v0.2 tuned"];
  document.querySelectorAll(".legend span").forEach((item, i) => (item.textContent = labels[i]));
  const query = el("filter").value.trim().toLowerCase();
  const scores = rows.map((row, i) => {
    const [oldId, oldName, oldEngine, , , tunedRate, previous] = models[i];
    const [id, name, engine] =
      mode === 4 ? [current05[i][0], current05[i][1], current05[i][5]] : [oldId, oldName, oldEngine];
    row.querySelector("strong").textContent = name;
    const [base, experiment, variant] = profileA[id] || [null, null, engine];
    const value =
      mode === 4
        ? experiment
        : mode === 3
          ? experiment
          : mode === 0
            ? base
            : mode === 2
              ? previous
              : original[id];
    const target =
      mode === 4 ? current05[i][2] : mode === 3 ? profileB[id][0] : mode === 0 ? experiment : tunedRate;
    row.querySelector(".bars i:last-child").style.width = `${target / 2.35}%`;
    const detail = row.querySelector("p");
    if (!detail.dataset.history) detail.dataset.history = detail.innerHTML;
    detail.innerHTML =
      mode === 4
        ? `Sustained service: ${current05[i][3]} tok/s. ${current05[i][6]} <a href="#models/${id}">Model details →</a>`
        : mode === 3
          ? `${engine} · ${profileB[id][1]} <a href="#models/${id}">View profile →</a>`
          : mode
            ? detail.dataset.history
            : `${variant} · ${id === "gemma" ? "Standalone prototype, separate from the HTTP server." : id === "bolt" ? "One experimental launch; the repeat was slower." : "Serving defaults retained."} <a href="#models/${id}">View profile →</a>`;
    const gain = value === null ? null : (target / value - 1) * 100;
    const delta = gain === null ? "New" : (gain > 0 ? "+" : "") + gain.toFixed(1) + "%";
    row.hidden = !`${name} ${engine} ${id} ${mode === 3 ? profileB[id][1] : mode ? "" : variant}`
      .toLowerCase()
      .includes(query);
    const first = value === null ? "—" : value.toFixed(2);
    row.querySelector(".bars i").style.width = `${(value || 0) / 2.35}%`;
    row.querySelector(".rates span").textContent = first;
    row.querySelector(".rates b").textContent = target.toFixed(2);
    const tag = row.querySelector(".delta") || document.createElement("small");
    tag.className = "delta" + (gain < 0 ? " down" : "");
    tag.textContent = delta;
    row.querySelector(".rates").append(tag);
    row
      .querySelector("summary")
      .setAttribute(
        "aria-label",
        `${name}, ${labels[0]} ${value === null ? "unavailable" : first}, ${labels[1]} ${target.toFixed(2)} tokens per second, ${delta}`,
      );
    const [memory, power] = desktopStats[id] || [Infinity, Infinity];
    return { row, index: i, rate: -target, gain: gain === null ? Infinity : -gain, memory, power };
  });
  const key = el("sort").value;
  el("rows").replaceChildren(...scores.sort((a, b) => a[key] - b[key]).map((x) => x.row));
  el("empty").hidden = rows.some((row) => !row.hidden);
  el("note").textContent =
    mode === 4
      ? "Short trials include optional optimizations. Expand a row for sustained service rates. Gemma ran standalone. Cascade has no matching v0.3 baseline."
      : mode === 3
        ? "Separate 32K experiments. Gemma ran standalone. Mistral’s gain is unconfirmed because idle VRAM varied. Only Inkling cleared the paired improvement rule in the final recheck."
        : mode === 0
          ? "Separate 32K runs. Gemma used a standalone prototype. Muse and Mistral moved from 32,512 to 32,768 usable tokens. The desktop defaults are unchanged."
          : (mode === 2
              ? "Bolt debuted in v0.2. Glimmer’s v0.1 result remains faster on this prompt."
              : "Default uses the original measurements, including Bolt’s three-run median without drafting. ") +
            " Hardware load, engines, context and quantization varied. These rates include reasoning and do not measure code quality.";
}
tabs.forEach((button, index) => (button.onclick = () => compare(comparisons[index])));
el("filter").oninput = el("sort").onchange = () => compare(active);
compare(4);
