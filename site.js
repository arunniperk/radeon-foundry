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
    "Default: 60.14 tok/s median across three 8K HIP runs (60.75, 58.11, 60.14). Target only, Flash Attention off, engine defaults for cache and placement. Tuned: LiLiCorr-4 with four CPU expert layers. Final: eight CPU expert layers to stay within the desktop memory limit.",
  ],
];
const el = (id) => document.getElementById(id);
const tabs = [...document.querySelectorAll(".tabs button")];
const picker = el("model");
const clone = el("commands").textContent;
const rows = models.map(([id, name, engine, size, desktop, tuned, old, note]) => {
  picker.add(new Option(name, id));
  const row = document.createElement("details");
  row.innerHTML = `<summary><strong>${name}</strong><span class="bars" aria-hidden="true"><i></i><i style="width:${tuned / 2.2}%"></i></span><span class="rates"><span></span><b>${tuned.toFixed(2)}</b></span></summary><p>${engine} · ${size ? `~${size} GiB model storage` : "Local weights required"}<br>${note}<br><a href="#setup">Set up ${name} →</a></p>`;
  row.querySelector("a").onclick = () => {
    picker.value = id;
    setup();
  };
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
const comparisons = [
  {
    labels: ["Default", "v0.2 tuned"],
    note: "Default shows the original baselines, including a separate target-only run for Bolt. Tuned shows selected v0.2 experiments. Engines, quantization and context varied between runs.",
  },
  {
    labels: ["Default", "v0.2 final"],
    note: "Default shows the original baselines. The final v0.2 desktop runs reserved extra VRAM for Gemma and moved more expert layers to the CPU for Bolt.",
  },
  {
    labels: ["v0.1", "v0.2 tuned"],
    note: "Historical v0.1 results compared with selected v0.2 experiments. Settings and machine load varied between runs. Bolt debuted in v0.2.",
  },
  {
    labels: ["v0.1", "v0.2 final"],
    note: "Historical v0.1 results compared with the same final desktop runs shown in Default vs v0.2 Final. Bolt debuted in v0.2.",
  },
];
function compare(mode) {
  tabs.forEach((button, index) => button.setAttribute("aria-pressed", String(index === mode)));
  const { labels, note } = comparisons[mode];
  document.querySelectorAll(".legend span").forEach((item, i) => (item.textContent = labels[i]));
  rows.forEach((row, i) => {
    const [id, name, , , desktop, tuned, previous] = models[i];
    const value = mode >= 2 ? previous : original[id];
    const target = mode === 1 || mode === 3 ? desktop : tuned;
    const first = value === null ? "—" : value.toFixed(2);
    row.querySelector(".bars i").style.width = `${(value || 0) / 2.2}%`;
    row.querySelector(".rates span").textContent = first;
    row.querySelector(".bars i + i").style.width = `${target / 2.2}%`;
    row.querySelector(".rates b").textContent = target.toFixed(2);
    row
      .querySelector("summary")
      .setAttribute(
        "aria-label",
        `${name}, ${labels[0]} ${value === null ? "unavailable" : first}, ${labels[1]} ${target.toFixed(2)} tokens per second`,
      );
  });
  el("note").textContent = note;
}
tabs.forEach((button, index) => (button.onclick = () => compare(index)));
function setup() {
  const [id, , engine, size] = models[picker.selectedIndex];
  el("size").textContent = size
    ? `${engine} · ~${size} GiB of model files, plus tools and build space.`
    : "Requires Gemma’s HIP server build and three local GGUF files. Set BOLT_DIR to your directory.";
  el("commands").textContent = size
    ? `${clone}\n\n./setup.sh ${id} --plan\n./setup.sh ${id}\n./setup.sh ${id} --verify\n./run.sh ${id}`
    : `# From the installed project directory\nexport BOLT_DIR=/path/to/your/gguf/files\nmanifest=$PWD/bolt.sha256\n(cd "$BOLT_DIR" && sha256sum -c "$manifest") && ./run.sh bolt`;
  el("hint").innerHTML = size
    ? 'Run one line at a time without sudo. Review the plan and <a href="https://github.com/arunniperk/radeon-foundry/blob/v0.2/SOURCES.md">third-party terms</a> before installation. Stop the server with Ctrl+C.'
    : '<a href="https://github.com/arunniperk/radeon-foundry/blob/v0.2/BOLT.md">Read the Bolt requirements</a> before running these commands.';
  el("copy").textContent = "Copy commands";
}
picker.onchange = setup;
el("copy").onclick = async () => {
  const text = el("commands").textContent;
  try {
    await navigator.clipboard.writeText(text);
    if (el("commands").textContent === text) el("copy").textContent = "Copied ✓";
  } catch {
    window.getSelection().selectAllChildren(el("commands"));
    el("copy").textContent = "Select and copy manually";
  }
};
compare(0);
setup();
