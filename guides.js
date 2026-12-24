const repo = "https://github.com/arunniperk/radeon-foundry",
  doc = repo + "/blob/v0.2/";
const profiles = {
  qwen4: [
    "STQ 3-bit Basalt",
    "32K",
    "DFlash2-8",
    "Optional vision at 128K with a six-token draft and NVFP4 cache. The installer provides the standard model.",
    `STQ_PROFILE=learn ./run.sh qwen4
# Send representative requests, then stop with Ctrl+C.
STQ_PROFILE=use ./run.sh qwen4`,
    "Caldera ranks experts from previous requests so frequently used weights can stay on the GPU. SQLite generation rose from 170.58 to 206.93 tok/s. Changing the update interval alone gave mixed results.",
    "yassinsolim/caldera",
    "STQ_RESERVE=1792",
  ],
  inkling: [
    "AD-IQ3_XXS",
    "32K",
    "DSpark-6",
    "Optional Q8 vision projector. Use INK_SPEC=32:5:p0.7:vision for images. Longer text profiles support 96K and 128K.",
    "INK_SPEC=32:6:p0.7 ./run.sh inkling",
    "The verifier checks draft tokens in groups. For repeated documents, a separate disk checkpoint restored 24,039 prompt tokens after restart in 150 ms versus 4,951 ms cold. A threaded reader took 225 ms.",
    "SaloQT/rdna4-amd-infer",
    "INK_SPEC=32:5:p0.7",
  ],
  gemma: [
    "QAT Q4_0",
    "8K",
    "Adaptive MTP-4",
    "Text profile with a matching assistant. The optional engine needs a separate build. A repeat at 210.66 tok/s reached 15,876 MiB, above the desktop guard.",
    "JOBS=4 bash build-llama boosts\nGEMMA_ENGINE=boosts-adaptive ./run.sh gemma",
    "Adaptive drafting adjusts how many tokens the main model verifies. In a paired 8K F16 trial it raised decode from 193.56 to 211.01 tok/s. A different matrix kernel schedule failed to improve both coding prompts consistently.",
    "stew675/llama-cpp-rdna-boosts",
    "GEMMA_RESERVE=2304 UBATCH=128",
  ],
  qwen38: [
    "IQ2_XS",
    "32K",
    "MTP-3",
    "Text and document editing. The 122B profile moves expert weights between host RAM and VRAM. Budget extra disk space for preparation.",
    "QWEN38_CHUNK=2048 QWEN38_CHECKPOINT=2048 ./run.sh qwen38",
    "Checkpoints save model state at intervals. Reusing an unchanged document cut question edits from 5.55 to 1.63 seconds. Edits to facts inside the document took 11% longer. Pinning a quarter of the expert cache reduced the hit rate.",
    "Niko1221/Strata",
    "QWEN38_RESERVE=2304",
  ],
  compact: [
    "NemoChonk Compact",
    "8K",
    "DMTP-5 + lookup",
    "Text profile. Automatic sizing pinned 30.48 GiB of host RAM for experts on the reference system. A separate optional EXL3 build supports longer documents.",
    "python3 build-compact-pool.py\nRF_MTP_POOL=1 ./run.sh compact",
    "The dynamic pool temporarily lends expert memory to prompt processing, then restores it for decode. A warm 3,871-token prompt fell from 4.139 to 2.322 seconds. Reducing pinned memory to 16 GiB increased SSD reads and slowed decode.",
    "Niko1221/Strata",
    "RF_COMPACT_RESERVE=2304",
  ],
  glimmer: [
    "EXL3 3.0 bpw",
    "64K",
    "DFlash2-15",
    "CPU vision and long documents. Experimental 256K Q4 cache passed recall at 241,832 tokens. Keep your TabbyAPI credentials private.",
    "GLIMMER_SPEC=64:15:1024:q6 ./run.sh glimmer",
    "Larger prompt chunks helped document latency. In a separate 128K Q6 test, two slots raised combined throughput from 87.84 to 132.31 tok/s across two requests. Increasing draft cache precision gave no consistent gain.",
    "parth-thakre/exl3-rdna4-recipes",
    "GLIMMER_SPEC=64:15:512:q6",
  ],
  bolt: [
    "REAP50 IQ2_XXS",
    "8K",
    "LiLiCorr-4",
    "Optional CPU vision with BOLT_VISION=1. The 74B parent was pruned to about 40.94 billion stored tensor elements. Supply the target, draft and projector locally.",
    "BOLT_CPU_MOE=4 BOLT_DEPTH=4 ./run.sh bolt",
    "At fixed four-layer CPU placement, the LiLiCorr draft raised decode from 56.57 to 95.22 tok/s. Moving eight layers to CPU freed GPU memory at a speed cost. The original target-only baseline used different settings.",
    "ggml-org/llama.cpp",
    "BOLT_CPU_MOE=8",
  ],
};
const faq = [
  [
    "The installer cannot find Python 3.12",
    "Use python3.12 --version and install the matching development and venv packages. If using a standalone interpreter, export PYTHON=/absolute/path/to/python3.12 before setup. Work in a writable directory without spaces.",
  ],
  [
    "Access denied on /dev/kfd or a render node",
    'Run id and ls -l /dev/kfd /dev/dri/renderD*. If your device nodes belong to render and video and you lack access, ask your administrator to grant the required groups. On Ubuntu the command for both is sudo usermod -aG render,video "$USER". Sign out and back in. Keep the installer unprivileged.',
  ],
  [
    "ROCm or HIP cannot find the RX 9070 XT",
    "Check that the amdgpu driver is loaded, the render node is accessible and the GPU unique ID is readable. The launcher checks for one matching AMD device with PCI ID 0x7550. If /dev/kfd is missing, fix the host driver before building.",
  ],
  [
    "The download stopped or the checksum failed",
    "Rerun setup for the same model to resume partial files. For a hash mismatch, compare the file with the pinned source in models.tsv or engines.tsv. Move only the confirmed bad copy aside and rerun setup, then verify. Keep the checksum check enabled.",
  ],
  [
    "The build stopped or ran out of space",
    "Check df -h . and the first compiler error. Confirm build-essential, patch, libnuma-dev and Python headers are installed. Leave room for archives and build products. All six downloadable profiles together need at least 300 GiB free.",
  ],
  [
    "GPU busy, VRAM guard or out of memory",
    "Stop other inference servers and GPU-heavy workloads. Try the desktop command on your model page. The benchmark guard is 15,850 MiB across the board, including desktop use. Extra reserve may move work onto the CPU.",
  ],
  [
    "The server port is busy or my client cannot connect",
    "Stop the previous server with Ctrl+C. Use the local /v1 address on the profile page. Glimmer requires the generated TabbyAPI key in src/tabbyAPI-*/api_tokens.yml. Keep it private. Leave local endpoints bound to loopback.",
  ],
  [
    "Bolt files are missing",
    "Bolt is a local-only profile. Install the Gemma HIP server, set BOLT_DIR to the folder with the three exact filenames in bolt.sha256 and run the verification step. The two 24GB labels identify auxiliary files.",
  ],
  [
    "Why is decode slower than the chart?",
    "Check the engine, cache precision, draft settings and context against the tuned command. Desktop load can force more work onto the CPU. Compare identical prompts and separate prompt time from decode. Some profiles optimize document reuse rather than raw token speed.",
  ],
];
const pages = {
  home: "Home",
  benchmarks: "Benchmarks",
  models: "Models",
  setup: "Installation",
  optimizations: "Optimizations",
  hardware: "Hardware",
  calculator: "VRAM calculator",
  releases: "Releases",
  troubleshooting: "Troubleshooting",
};
const stats = (data) =>
  `<dl>${data.map(([label, value]) => `<div><dt>${label}</dt><dd>${value}</dd></div>`).join("")}</dl>`;
const terminal = (text) =>
  `<div class="panel snippet"><div class="terminal">Bash<button data-copy>Copy commands</button></div><pre><code>${text}</code></pre></div>`;
const section = (heading, body) => `<article><h3>${heading}</h3><div>${body}</div></article>`;
const source = (id) => `<a href="https://github.com/${profiles[id][6]}">${profiles[id][6]} ↗</a>`;
const gpuGroups = [
  [
    "RDNA 4 · Desktop",
    ["9050", 8],
    ["9060 XT", 8],
    ["9060 XT", 16],
    ["9060 XT LP", 16],
    ["9070 GRE", 12],
    ["9070", 16],
    ["9070 XT", 16],
  ],
  [
    "RDNA 3 · Desktop",
    ["7600", 8],
    ["7650 GRE", 8],
    ["7600 XT", 16],
    ["7700", 16],
    ["7700 XT", 12],
    ["7800 XT", 16],
    ["7900 GRE", 16],
    ["7900 XT", 20],
    ["7900 XTX", 24],
  ],
  [
    "RDNA 2 · Desktop",
    ["6600", 8],
    ["6600 XT", 8],
    ["6650 XT", 8],
    ["6700", 10],
    ["6700 XT", 12],
    ["6750 GRE", 10],
    ["6750 GRE", 12],
    ["6750 XT", 12],
    ["6800 3456SP", 16],
    ["6800", 16],
    ["6800 XT", 16],
    ["6900 XT", 16],
    ["6950 XT", 16],
  ],
  [
    "RDNA 3 · Mobile",
    ["7600S", 8],
    ["7700S", 8],
    ["7600M", 8],
    ["7600M XT", 8],
    ["7800M", 12],
    ["7900M", 16],
  ],
  [
    "RDNA 2 · Mobile",
    ["6600M", 8],
    ["6650M", 8],
    ["6650M XT", 8],
    ["6700S", 8],
    ["6700M", 10],
    ["6800S", 8],
    ["6800M", 12],
    ["6850M XT", 12],
  ],
];
function gpuOptions() {
  return gpuGroups
    .map(
      ([group, ...cards]) =>
        `<optgroup label="${group}">${cards
          .map(([name, gb]) => {
            const reference = name === "9070 XT";
            const provisional = ["6800 3456SP", "7700"].includes(name);
            return `<option value="${name}-${gb}" data-mib="${reference ? 16304 : gb * 1024}" ${reference ? "selected" : ""}>RX ${name} · ${gb} GB${provisional ? " (provisional)" : ""}</option>`;
          })
          .join("")}</optgroup>`,
    )
    .join("");
}
function memoryPlan() {
  const form = el("memory-plan"),
    results = el("memory-results");
  if (!form.checkValidity()) {
    results.textContent = "Enter whole MiB for memory values and a positive RAM capacity.";
    return;
  }
  const total = Number(el("board").value),
    extra = Number(el("extra").value);
  if (extra >= Math.min(total, 15850)) {
    results.textContent = "Extra VRAM use must be below both board capacity and the 15,850 MiB guard.";
    return;
  }
  const budget = Math.min(total - extra, 15850 - extra),
    target = el("target").value;
  const verified =
    el("gpu").value === "9070 XT-16" &&
    el("platform").value === "rx" &&
    total === 16304 &&
    Number(el("host-ram").value) === 64;
  const items = models
    .filter(([id]) => target === "all" || target === id)
    .map(([id, name, , disk]) => {
      const peak = desktopStats[id][0],
        margin = budget - peak;
      const storage = disk == null ? "Local files" : `~${disk} GiB storage`;
      return `<div class="estimate"><div><a href="#models/${id}">${name}</a><small>${profiles[id][1]} context · ${storage}</small></div><div><div class="vbar"><i style="width:${Math.min(100, (peak / budget) * 100)}%"></i></div><small>${peak.toLocaleString("en-US")} MiB measured</small></div><b>${Math.abs(margin).toLocaleString("en-US")} MiB ${margin < 0 ? "over budget" : "to spare"}</b></div>`;
    });
  results.innerHTML = `<p><strong>${verified ? "Reference hardware selected" : "Untested configuration"}</strong> · ${budget.toLocaleString("en-US")} MiB comparison budget</p><p>${verified ? "These profiles ran separately on this hardware. Desktop load can change the result." : "Memory comparison only. The installer checks for an RX 9070 XT. Other GPUs and operating systems are unverified; minimum system RAM is unknown."}</p>${items.join("")}`;
}
function content(page, id) {
  if (page === "calculator")
    return `<p>Compare a memory budget with seven measured desktop runs. Each peak includes the display and other applications. Add only the extra VRAM use you expect beyond that workload.</p>
    <form id="memory-plan">
    <label>Radeon GPU<select id="gpu">${gpuOptions()}<option value="custom">Custom capacity</option></select></label>
    <label>Board capacity (MiB)<input id="board" type="number" required min="1" max="1048576" value="16304"></label>
    <label>Extra VRAM use (MiB)<input id="extra" type="number" min="0" max="1048576" value="0" required></label>
    <label>System<select id="platform"><option value="rx">Linux x86-64</option><option value="other">Other platform</option></select></label>
    <label>System RAM (GiB)<input id="host-ram" type="number" min="1" max="65536" value="64" required></label>
    <label>Model<select id="target"><option value="all">All seven profiles</option>${models.map(([key, name]) => `<option value="${key}" ${id === key ? "selected" : ""}>${name}</option>`).join("")}</select></label>
    <button type="reset">Reset</button></form>
    <p>Choose from 29 desktop and 14 mobile configurations. The RX 9070 XT uses the measured capacity of 16,304 MiB. Other cards use nominal capacity. You can enter the value reported by your system. Provisional entries have unconfirmed retail availability.</p>
    <div id="memory-results" aria-live="polite"></div><p>Budget = the smaller of board capacity and the 15,850 MiB benchmark guard, minus extra use. Bars show the fraction consumed by each measured peak and stop at 100%. These figures use the <a href="#hardware">desktop settings</a>. Tuned profiles, longer prompts and concurrent requests can use more. Storage is separate from RAM; Bolt requires local files.</p>`;
  if (page === "models") {
    if (!profiles[id])
      return `<p>Choose a profile for memory measurements, launch settings and capabilities. Context is the size configured for the tuned run.</p><div class="catalog">${models.map(([key, name, engine, , , ,]) => `<a href="#models/${key}"><b>${name}</b><span>${engine}</span><span>${profiles[key][1]} · ${profiles[key][2]}</span><span>${models.find((m) => m[0] === key)[5].toFixed(2)} tok/s ↗</span></a>`).join("")}</div>`;
    const [, name, engine, size, , rate, , note] = models.find((m) => m[0] === id),
      [format, ctx, draft, cap, cmd, why, , fallback] = profiles[id];
    return (
      `<p>${engine} · ${format} · ${draft}</p>${stats([
        ["v0.2 tuned", rate.toFixed(2) + " tok/s"],
        ["Context", ctx],
        ["Model storage", size ? "~" + size + " GiB" : "~15 GiB local"],
        ["Desktop peak", desktopStats[id][0].toLocaleString("en-US") + " MiB"],
      ])}<p>${cap}</p><p>Tested on 16 GB VRAM and 64 GB system RAM. Minimum RAM has not been established. Desktop peaks include other applications.</p><a href="#setup/${id}">Install ${name} →</a>` +
      section(
        "Tuned launch",
        `<p>${note}</p>${terminal(cmd)}<p>After installation, connect to http://127.0.0.1:${id === "inkling" ? 8097 : id === "glimmer" ? 8096 : 8081}/v1. Stop with Ctrl+C before switching profiles.</p>`,
      ) +
      section(
        "Desktop check",
        `<p>For a separate comparison under desktop load, use these settings from a fresh shell${id === "bolt" ? " with BOLT_DIR set" : ""}.</p>${terminal(fallback + " ./run.sh " + id)}<a href="#hardware">View desktop measurements →</a>`,
      ) +
      section(
        "How it works",
        `<p>${why}</p>${source(id)} · <a href="${doc + (id === "bolt" ? "BOLT" : "SOURCES")}.md">Files and credits ↗</a>`,
      )
    );
  }
  if (page === "optimizations")
    return (
      `<p>Each comparison below measures one workload. Drafting predicts tokens for the main model to verify. Expert placement determines which weights stay close to the GPU.</p><a href="${doc}OPTIMIZATIONS.md">Full test checklist ↗</a> · <a href="${doc}SOURCES.md">Sources and credits ↗</a>` +
      models
        .map(([key, name]) =>
          section(
            name,
            `<p>${profiles[key][5]}</p>${source(key)} · <a href="#models/${key}">Launch settings →</a>`,
          ),
        )
        .join("")
    );
  if (page === "hardware")
    return (
      `<p>One verified Linux system. The desktop and inference share the same GPU.</p>${stats([
        ["Graphics", "RX 9070 XT"],
        ["VRAM", "16 GB"],
        ["CPU", "Ryzen 7 5800X"],
        ["RAM", "64 GB"],
      ])}` +
      section(
        "Compatibility",
        `<p><b>Verified:</b> RX 9070 XT, gfx1201, Linux x86-64 with AMDGPU and HIP. Seven profiles passed in separate launches.</p><p><b>Community reports:</b> No additional verified configurations listed. Include GPU, driver, operating system, RAM, model, settings and results. Remove personal paths and generated text.</p><p><b>Untested:</b> Other GPUs, multi-GPU setups and Windows. The installer checks device identity.</p><a href="${repo}/issues/new?title=Hardware%20report%3A%20">Submit a hardware report ↗</a>`,
      ) +
      `<h3>Desktop stability checks</h3><p>Separate single runs under desktop load. Peak VRAM and mean board power cover the whole trial. The tuned performance chart uses different launches.</p><div class="table"><table><thead><tr><th>Profile</th><th>Decode<br>tok/s</th><th>Peak<br>MiB</th><th>Mean<br>W</th></tr></thead><tbody>${models.map(([key, name, , , rate]) => `<tr><td><a href="#models/${key}">${name}</a></td><td>${rate.toFixed(2)}</td><td>${desktopStats[key][0]}</td><td>${desktopStats[key][1].toFixed(2)}</td></tr>`).join("")}</tbody></table></div><p>Guard: 15,850 MiB. The desktop Bolt run left only 35 MiB below it. <a href="${doc}PLAN.md">Regression settings ↗</a></p>`
    );
  if (page === "releases")
    return (
      section(
        "v0.2 · 23 Dec 2026",
        `<p>Seven profiles, including local Bolt. Adds learned expert placement, saved prompts, document checkpoints and concurrent Glimmer requests.</p><a href="${repo}/releases/tag/v0.2">Release notes ↗</a> · <a href="${repo}/releases/download/v0.2/radeon-foundry-v0.2.zip">Download ZIP</a> · <a href="${repo}/releases/download/v0.2/radeon-foundry-v0.2.zip.sha256">SHA-256</a><p>Save both files in one directory and check the archive before extraction.</p>${terminal("sha256sum -c radeon-foundry-v0.2.zip.sha256")}<p>Expected SHA-256: <code>cb5c1d017d1b52ca022dabc447bb72156077885fde180e1b8e6661d790f91319</code></p>`,
      ) +
      section(
        "v0.1 · 22 Dec 2026",
        `<p>Six Linux profiles with HIP inference, setup scripts and benchmark tools. Bolt arrived in v0.2.</p><a href="${repo}/releases/tag/v0.1">Release notes and source archives ↗</a>`,
      )
    );
  return `<p>Search by symptom or error. <a href="${repo}/issues">View GitHub issues ↗</a></p><input id="symptom" type="search" placeholder="Try VRAM, HIP or checksum" aria-label="Filter troubleshooting"><p id="no-fix" hidden>No match. Try a shorter term.</p>${faq.map(([q, a], i) => `<details ${String(i) === id ? "open" : ""}><summary><strong>${q}</strong></summary><p>${a}</p></details>`).join("")}`;
}
let step = 0;
function setup() {
  const [id, name, engine, size] = models[picker.selectedIndex];
  const key = size ? id : "gemma";
  const steps = [
    [
      "Prepare",
      `# Ubuntu 24.04\nsudo apt update\nsudo apt install git curl ca-certificates build-essential patch python3.12 python3.12-dev python3.12-venv libnuma-dev\nid\nls -l /dev/kfd /dev/dri/renderD*\ndf -h .`,
      "Check GPU access and free space. Only package installation needs sudo. Run one line at a time.",
    ],
    [
      "Plan",
      `${clone}\nchmod +x setup.sh run.sh\n./setup.sh ${key} --plan`,
      `Use a writable path without spaces. Review <a href="${doc}SOURCES.md">sources and terms ↗</a>. ${size ? "Skip cloning if already in the release directory." : "Bolt uses the Gemma build. This installs Gemma too, unless already set up."}`,
    ],
    [
      "Install",
      `./setup.sh ${key}`,
      `Approve downloads only after reviewing the plan. Run without sudo. ${size ? "Repeat after an interrupted download." : 'Provide the three <a href="' + doc + 'BOLT.md">Bolt files ↗</a> separately.'}`,
    ],
    [
      "Verify",
      `./setup.sh ${key} --verify` +
        (size
          ? ""
          : `\nexport BOLT_DIR=/path/to/your/gguf/files\nmanifest=$PWD/bolt.sha256\n(cd "$BOLT_DIR" && sha256sum -c "$manifest")`),
      "Continue only if all hashes match. " +
        (size ? "" : "Replace the sample directory and keep this terminal open."),
    ],
    [
      "Launch",
      `./run.sh ${id}`,
      `Default launch. Keep the server local. Stop with Ctrl+C. <a href="#models/${id}">View tuned commands and port →</a>`,
    ],
  ];
  el("size").innerHTML =
    `${engine} · ${size ? "~" + size + " GiB of model files" : "~15 GiB of local GGUF files plus the Gemma installation"}, plus tools and build space. <a href="#models/${id}">View profile →</a>`;
  el("steps").innerHTML = steps
    .map(([label], i) => `<button aria-pressed="${i === step}">${i + 1}. ${label}</button>`)
    .join("");
  Array.from(el("steps").children).forEach(
    (btn, i) =>
      (btn.onclick = () => {
        step = i;
        setup();
        el("steps").children[i].focus();
      }),
  );
  el("commands").textContent = steps[step][1];
  el("hint").innerHTML = steps[step][2];
  el("back").disabled = step === 0;
  el("next").textContent = step === 4 ? "View tuned settings →" : "Next →";
  el("copy").textContent = "Copy commands";
}
el("back").onclick = () => {
  step--;
  setup();
};
el("next").onclick = () => {
  if (step === 4) location.hash = "models/" + picker.value;
  else {
    step++;
    setup();
  }
};
picker.onchange = () => {
  step = 0;
  setup();
  history.replaceState(null, "", "#setup/" + picker.value);
};
function closeMenus() {
  for (const id of ["menu", "more"]) el(id).setAttribute("aria-expanded", "false");
  el("navigation").classList.remove("open");
}
function route() {
  closeMenus();
  const [slug, key] = location.hash.slice(1).split("/");
  const page = Object.hasOwn(pages, slug) ? slug : "home",
    id = models.some((m) => m[0] === key) ? key : undefined;
  const home = ["home", "setup", "benchmarks"].includes(page);
  el("landing").hidden = !home;
  el("guide").hidden = home;
  const title = page === "models" && id ? models.find((m) => m[0] === id)[1] : pages[page];
  document.title = page === "home" ? "Radeon Foundry · Local AI on AMD Radeon" : title + " · Radeon Foundry";
  if (page === "setup") {
    if (id) picker.value = id;
    step = 0;
    setup();
  }
  if (!home) {
    el("guide").innerHTML =
      `<a href="#home">Home</a>${page === "models" && id ? ' / <a href="#models">Models</a>' : ""}<h1>${title}</h1>` +
      content(page, page === "troubleshooting" ? key : id);
    if (page === "calculator") {
      const form = el("memory-plan");
      form.oninput = (event) => {
        if (event.target.id === "gpu") {
          const mib = event.target.selectedOptions[0].dataset.mib;
          if (mib) el("board").value = mib;
        }
        memoryPlan();
      };
      form.onsubmit = (e) => e.preventDefault();
      form.onreset = () => requestAnimationFrame(memoryPlan);
      memoryPlan();
    }
    if (page === "troubleshooting")
      el("symptom").oninput = (e) => {
        const items = [...document.querySelectorAll("#guide details")];
        items.forEach(
          (item) => (item.hidden = !item.textContent.toLowerCase().includes(e.target.value.toLowerCase())),
        );
        el("no-fix").hidden = items.some((item) => !item.hidden);
      };
  }
  requestAnimationFrame(() => {
    const target = document.querySelector("#guide details[open]") || el(page);
    if ((home && page !== "home") || (page === "troubleshooting" && key)) target.scrollIntoView();
    else window.scrollTo(0, 0);
  });
}
const entries = [
  ["articles.html", "Technical articles", "blog Qwen4 Qwen3.8 engineering"],
  ...Object.entries(pages),
  ...models.map(([id, name, engine]) => ["models/" + id, name, engine + " " + profiles[id].join(" ")]),
  ...faq.map(([q, a], i) => ["troubleshooting/" + i, q, a]),
];
function find() {
  const q = el("query").value.toLowerCase().trim();
  el("hits").innerHTML =
    entries
      .filter((entry) => entry.join(" ").toLowerCase().includes(q))
      .map(([path, label]) => `<a href="${path.endsWith(".html") ? "" : "#"}${path}">${label}</a>`)
      .join("") || "<p>No results. Try a model name or a shorter phrase.</p>";
}
function openSearch() {
  closeMenus();
  el("query").value = "";
  find();
  el("finder").showModal();
  el("query").focus();
}
el("query").oninput = find;
el("search").onclick = openSearch;
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    openSearch();
  }
  if (e.key === "Escape") closeMenus();
  if (e.key === "Enter" && e.target === el("query")) {
    e.preventDefault();
    el("hits").querySelector("a")?.click();
  }
});
el("menu").onclick = () =>
  el("menu").setAttribute("aria-expanded", el("navigation").classList.toggle("open"));
el("more").onclick = () =>
  el("more").setAttribute("aria-expanded", el("more").getAttribute("aria-expanded") !== "true");
function theme(light) {
  document.documentElement.classList.toggle("light", light);
  el("theme").setAttribute("aria-pressed", light);
  document.querySelector("meta[name=theme-color]").content = light ? "#f5f6fb" : "#0b0d12";
  try {
    localStorage.setItem("rf-light", String(light));
  } catch {}
}
try {
  theme(localStorage.getItem("rf-light") === "true");
} catch {}
el("theme").onclick = () => theme(!document.documentElement.classList.contains("light"));
document.addEventListener("click", async (e) => {
  const link = e.target.closest("a");
  if (link || !e.target.closest("nav,#menu")) closeMenus();
  if (link) {
    if (el("finder").open) el("finder").close();
    if (link.hash === location.hash && link.getAttribute("href").startsWith("#")) route();
  }
  const button = e.target.closest("#copy,[data-copy]");
  if (button) {
    const code = button.closest(".panel").querySelector("code");
    try {
      await navigator.clipboard.writeText(code.textContent);
      button.textContent = "Copied ✓";
    } catch {
      window.getSelection().selectAllChildren(code);
      button.textContent = "Copy selection manually";
    }
  }
});
window.addEventListener("hashchange", route);
setup();
route();
