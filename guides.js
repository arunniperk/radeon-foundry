const repo = "https://github.com/arunniperk/radeon-foundry",
  doc = repo + "/blob/v0.4/";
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
  downloads: "Downloads",
  reference: "Lightweight benchmarks",
  leaderboard: "Community leaderboard",
  "gpu-testing": "Help test your GPU",
  optimizations: "Optimizations",
  hardware: "Hardware",
  releases: "Releases",
  troubleshooting: "Troubleshooting",
};
const stats = (data) =>
  `<dl>${data.map(([label, value]) => `<div><dt>${label}</dt><dd>${value}</dd></div>`).join("")}</dl>`;
const terminal = (text) =>
  `<div class="panel snippet"><div class="terminal">Bash<button data-copy>Copy commands</button></div><pre><code>${text}</code></pre></div>`;
const section = (heading, body) => `<article><h3>${heading}</h3><div>${body}</div></article>`;
const source = (id) => `<a href="https://github.com/${profiles[id][6]}">${profiles[id][6]} ↗</a>`;
const release05 = `${repo}/releases/download/v0.5-rc2/`;
const guide05 = `${repo}/blob/v0.5-rc2/docs/`;
const packages05 = [
  ["deb", "Debian, Ubuntu & Mint"],
  ["rpm", "Fedora & openSUSE"],
  ["pkg.tar.zst", "Arch & Manjaro"],
  ["AppImage", "AppImage"],
  ["run", "Per-user installer"],
  ["tar.gz", "Portable archive"],
];
function installers05() {
  return `<p>v0.5 RC2 · Linux x86-64. Choose one. All six include the same desktop application and RF Core. Models download separately.</p><div class="catalog">${packages05.map(([ext, title]) => `<a href="${release05}radeon-foundry-0.5.0-rc2-x86_64.${ext}"><b>${title}</b><span>Download .${ext} ↓</span></a>`).join("")}</div><p><a href="${release05}SHA256SUMS">SHA-256 checksums</a> · <a href="${guide05}LINUX-INSTALLERS.md">Install and remove</a> · <a href="${repo}/releases/tag/v0.5-rc2">All release files</a></p><p>Unsigned preview tested on Linux Mint. Requires glibc 2.35+ and GTK 3. Local inference targets the RX 9070 XT reference setup at PCI 0d:00.0. Other GPU placements are unverified.</p>`;
}
function content(page, id) {
  if (page === "leaderboard") return `<div id="board"></div>`;
  if (page === "gpu-testing") {
    const branch = `${repo}/tree/v0.4`;
    const testingDocs = `${repo}/blob/v0.4`;
    return (
      `<p>Do you run Linux on an RX 9070 or RX 9060 XT 16 GB? These are the first two cards we’d like to test beyond our RX 9070 XT. Other Radeon owners are welcome, too. <a href="#leaderboard/coverage">Check GPU coverage →</a></p>` +
      stats([
        ["Candidate configurations", "43"],
        ["Tested locally", "1"],
        ["Standard model", "1.28 GB"],
      ]) +
      section(
        "Check your hardware",
        `<p>Use the v0.4 release as a normal user. This checks your Linux GPU inventory without downloading a model or changing drivers. Keep the terminal output private.</p>${terminal(`git clone --depth 1 --branch v0.3 ${repo}.git rf-gpu-test\ncd rf-gpu-test\n./community-test.sh hardware`)}<a href="${branch}">Inspect the release ↗</a>`,
      ) +
      section(
        "Run three launches",
        `<p>Use one AMD GPU, Python 3.11+ and a trusted HIP llama-server built for your card. Replace the example path below. Stop any service on port 8081. The runner asks before fetching missing weights.</p>${terminal("./community-test.sh standard --server /absolute/path/to/llama-server")}<p>Each launch generates 512 tokens with Qwen3 1.7B at 4K context. The runner checks full GPU placement and reports the median. The optional stability test is scored separately.</p><a href="${testingDocs}/COMMUNITY_TEST.md">Read the protocol ↗</a>`,
      ) +
      section(
        "Share a reviewed report",
        `<p>Replace TIMESTAMP with the number in the printed folder name. Validation stays on your machine. Review the JSON before sharing. Exclude private paths, prompts, serial numbers and raw logs.</p>${terminal("python3 -B validate_report.py logs/community-TIMESTAMP/report.json")}<p>Include your GPU and VRAM, driver, engine revision and any failed checks. If the engine won’t start, describe the failure without posting your raw log.</p><a href="${repo}/discussions/2">Join the testing discussion ↗</a> · <a href="${testingDocs}/BOARD_REVIEW.md">Review checklist ↗</a>`,
      )
    );
  }
  if (page === "reference")
    return (
      `<p>RX 9070 XT · HIP · Q4_K_M · 4K context. Six launches per setting, 512 generated tokens each. Rates exclude prompt processing.</p><label for="statistic">Decode tokens per second</label><select id="statistic"><option>Median</option><option>Mean</option></select><div id="refRates" aria-live="polite"></div>` +
      section(
        "Which setting to use?",
        `<p>Baseline had higher medians on all three models. The tuning trial had higher means. We kept the baseline default because the improvement was inconsistent.</p><p>Baseline uses Flash Attention off and automatic GPU offload. The trial enables Flash Attention, requests all layers on the GPU and reduces microbatch size from 512 to 128.</p><p>All 36 launches generated text. Both Qwen models returned exactly 4 in the arithmetic check. SmolLM2 missed the number-only format. This 512-token test is separate from the coding benchmarks.</p><a href="${repo}/tree/main/evidence/reference">Raw results and method ↗</a> · <a href="#downloads">Downloads</a>`,
      )
    );
  if (page === "downloads")
    return (
      installers05() +
      section(
        "First launch",
        `<p>Choose Local to download a <a href="#models">tested model</a> and its matching engine. Choose Remote Client to pair a laptop without installing inference engines. Change modes in Settings. <a href="${guide05}RF-CONNECT.md">Pair two computers ↗</a></p>`,
      ) +
      section(
        "Legacy v0.4 · individual files",
        `<label for="category">Category</label><select id="category"><option>Models</option><option>Engines</option><option>Files</option><option>Hardware</option></select><label for="package">Size and selection</label><select id="package"></select><div id="selection" aria-live="polite"></div>`,
      ) +
      section(
        "First time here?",
        `<p>Use the v0.4 archive or clone the repository. Use Python 3.11+ and curl on Linux.</p>${terminal(clone)}<p>Run your selected command inside radeon-foundry. Review the source and terms before confirming. The menu verifies SHA-256 and reuses valid files.</p><a href="${repo}/blob/v0.4/README.md#choose-downloads-by-size">Read the download guide ↗</a>`,
      ) +
      section(
        "Storage and setup",
        `<p>Decimal sizes exclude dependencies, Qwen3.8 MTP and converted copies. Bolt requires local files. For a runnable profile, follow the installation steps after downloading.</p><a href="#setup">Installation →</a>`,
      )
    );
  if (page === "models" && id !== "bolt") {
    const list = current05.filter((row) => !id || row[0] === id);
    if (!id)
      return `<p>v0.5 RC2 · 32K trial rates. Open a model for sustained results and source storage. Allow extra space for engines and preparation.</p><div class="catalog">${list.map(([k, n, t, , g, f]) => `<a href="#models/${k}"><b>${n}</b><span>${g} GiB · ${f}</span><span>${t.toFixed(2)} tok/s ↗</span></a>`).join("")}</div>`;
    const [k, n, t, r, g, f, remark] = list[0];
    return (
      `<p>${f} · ${g} GiB of source files. Trial: ${t.toFixed(2)} tok/s. Sustained service: ${r} tok/s. ${remark}</p><img style="width:100%;height:auto" src="performance/${{ compact: "mistral", glimmer: "muse" }[k] || k}.svg" alt="${n} selected test and reference"><p>The card shows a selected run. Service rechecks above can differ.</p>` +
      section(
        "Install this model",
        `<p>Open the <a href="#downloads">Linux app</a> in Local mode. Select ${n} in Downloads. Standard, Maximum Speed and Maximum Quality start at 32K. Long Context requests 256K when memory permits. <a href="${guide05}DOWNLOADS-05.md">Files and prerequisites ↗</a></p>`,
      )
    );
  }
  if (page === "models") {
    if (!profiles[id])
      return `<p>Choose a profile for memory measurements, launch settings and capabilities. The catalog shows historical v0.2 tuned rates and context sizes. Open a model for both 32K experiments.</p><div class="catalog">${models.map(([key, name, engine, , , ,]) => `<a href="#models/${key}"><b>${name}</b><span>${engine}</span><span>${profiles[key][1]} · ${profiles[key][2]}</span><span>${models.find((m) => m[0] === key)[5].toFixed(2)} tok/s ↗</span></a>`).join("")}</div>`;
    const [, name, engine, size, , rate, , note] = models.find((m) => m[0] === id),
      [format, ctx, draft, cap, cmd, why, , fallback] = profiles[id];
    return (
      `<p>${engine} · ${format} · ${draft}</p>${stats([
        ["v0.4 · 32K experiment", profileB[id][0].toFixed(2) + " tok/s"],
        ["v0.3 · 32K experiment", profileA[id][1].toFixed(2) + " tok/s"],
        ["v0.2 tuned", rate.toFixed(2) + " tok/s"],
        ["v0.2 context", ctx],
        ["Model storage", size ? "~" + size + " GiB" : "~15 GiB local"],
        ["Desktop peak", desktopStats[id][0].toLocaleString("en-US") + " MiB"],
      ])}<p>${cap}</p><p>Tested on 16 GB VRAM and 64 GB system RAM. Minimum RAM has not been established. Desktop peaks include other applications.</p><a href="#setup/${id}">Install ${name} →</a>` +
      section(
        "32K experiment",
        `<p>v0.4: ${profileB[id][1]}</p><p>v0.3: ${profileA[id][2]}: ${profileA[id][0].toFixed(2)} → ${profileA[id][1].toFixed(2)} tok/s across separate runs. The command below uses the earlier serving profile.</p><a href="#benchmarks">Compare all seven →</a>`,
      ) +
      section(
        "Tuned launch · v0.2",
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
      section("v0.5 · Specialized workloads",`<p>These experiments use different prompts and optional local workers. Use the <a href="#benchmarks">32K comparison</a> for the seven-model overview.</p><div class="catalog">${[['qwen4-direct','Qwen4 · direct coding'],['muse-lru','Muse · LRU cache exercise'],['muse-coding','Muse · varied coding'],['mistral-packed','Mistral · CPU packing'],['gemma-standalone','Gemma · standalone']].map(([id,name])=>`<a href="performance/${id}.svg"><b>${name}</b><span>Open measurements ↗</span></a>`).join('')}</div>`) +
      `<h3>Earlier experiments</h3><p>Each comparison below measures one workload. Drafting predicts tokens for the main model to verify. Expert placement determines which weights stay close to the GPU.</p><a href="${doc}OPTIMIZATIONS.md">Full test checklist ↗</a> · <a href="${doc}SOURCES.md">Sources and credits ↗</a>` +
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
        `<p><b>Verified:</b> RX 9070 XT, gfx1201, Linux x86-64 with AMDGPU and HIP. Seven profiles passed in separate launches.</p><p><b>Community reports:</b> <a href="#leaderboard/coverage">Check current GPU coverage</a>. Include GPU, driver, operating system, RAM, model, settings and results. Remove personal paths and generated text.</p><p><b>Untested:</b> Other GPUs, multi-GPU setups and Windows. The installer checks device identity.</p><a href="${repo}/issues/new?title=Hardware%20report%3A%20">Submit a hardware report ↗</a>`,
      ) +
      `<h3>Historical v0.2 desktop stability checks</h3><p>Separate single runs under desktop load. Peak VRAM and mean board power cover the whole trial. The tuned performance chart uses different launches.</p><div class="table"><table><thead><tr><th>Profile</th><th>Decode<br>tok/s</th><th>Peak<br>MiB</th><th>Mean<br>W</th></tr></thead><tbody>${models.map(([key, name, , , rate]) => `<tr><td><a href="#models/${key}">${name}</a></td><td>${rate.toFixed(2)}</td><td>${desktopStats[key][0]}</td><td>${desktopStats[key][1].toFixed(2)}</td></tr>`).join("")}</tbody></table></div><p>Guard: 15,850 MiB. The desktop Bolt run left only 35 MiB below it. <a href="${doc}PLAN.md">Regression settings ↗</a></p>`
    );
  if (page === "releases")
    return (
      section(
        "v0.5 RC2 · Console returns to Control Center",
        `<p>Choose Console below Chat in the Local sidebar to watch decode, prefill, memory and live requests. Return to Chat without losing your draft. RC2 also improves long prompts and RF Connect errors. RF Core manages downloads, GPU access and four profiles per model. Cascade-3 replaces Bolt.</p><a href="#downloads">Six Linux installers →</a> · <a href="${guide05}RELEASE-NOTES-0.5.md">Release notes ↗</a> · <a href="${release05}RadeonFoundry-0.5-source.zip">Source ZIP</a> · <a href="${release05}RadeonFoundry-0.5-source.zip.sha256">SHA-256</a>`,
      ) +
      section(
        "v0.4 · Profile B and 32K validation",
        `<p>Inkling reached 182.05 tok/s with greedy DSpark-6. Compare all seven profiles and explore the separate Qwen4 and Gemma experiments.</p><a href="#benchmarks">Compare results →</a> · <a href="${doc}FINAL-04.md">Validation ↗</a> · <a href="${doc}CHANGELOG.md">Changelog ↗</a><p>The source ZIP includes Rust and Electron client prototypes. They require a separate workstation service. Weights, compiled engines and private builds are excluded.</p><a href="${repo}/releases/tag/v0.4">Release notes ↗</a> · <a href="${repo}/releases/download/v0.4/RadeonFoundry-0.4-source.zip">Download ZIP</a> · <a href="${repo}/releases/download/v0.4/RadeonFoundry-0.4-source.zip.sha256">SHA-256</a>${terminal("sha256sum -c RadeonFoundry-0.4-source.zip.sha256")}`,
      ) +
      section(
        "v0.3 · 32K experiments and community testing",
        `<p>Six experimental rates exceeded the earlier desktop measurements. Muse slipped 0.5%. Gemma used a standalone engine. Server defaults stay unchanged.</p><a href="#benchmarks">Explore the chart →</a> · <a href="profile-a.svg">Open graphic ↗</a> · <a href="${doc}CHANGELOG.md">Changelog ↗</a><p>Check AMD hardware locally, run a fixed reference test or compare your own settings.</p><a href="${repo}/releases/tag/v0.3">Release notes ↗</a> · <a href="${repo}/releases/download/v0.3/radeon-foundry-v0.3.zip">Download ZIP</a> · <a href="${repo}/releases/download/v0.3/radeon-foundry-v0.3.zip.sha256">SHA-256</a>${terminal("sha256sum -c radeon-foundry-v0.3.zip.sha256")}`,
      ) +
      section(
        "v0.2 · 23 Dec 2026",
        `<p>Seven profiles, including local Bolt. Adds learned expert placement, saved prompts, document checkpoints and concurrent Glimmer requests.</p><p>The <a href="#downloads">smallest-first download menu</a> is available on main after this archive.</p><a href="${repo}/releases/tag/v0.2">Release notes ↗</a> · <a href="${repo}/releases/download/v0.2/radeon-foundry-v0.2.zip">Download ZIP</a> · <a href="${repo}/releases/download/v0.2/radeon-foundry-v0.2.zip.sha256">SHA-256</a><p>Save both files in one directory and check the archive before extraction.</p>${terminal("sha256sum -c radeon-foundry-v0.2.zip.sha256")}<p>Expected SHA-256: <code>cb5c1d017d1b52ca022dabc447bb72156077885fde180e1b8e6661d790f91319</code></p>`,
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
    id = models.some((m) => m[0] === key) || (page === "models" && key === "cascade") ? key : undefined;
  const home = ["home", "setup", "benchmarks"].includes(page);
  el("landing").hidden = !home;
  el("guide").hidden = home;
  const title =
    page === "models" && id
      ? (current05.find((m) => m[0] === id) || models.find((m) => m[0] === id))[1]
      : pages[page];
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
    if (page === "leaderboard") mountBoard(key);
    if (page === "reference") {
      const statistic = el("statistic");
      statistic.onchange = () => {
        el("refRates").innerHTML = [
          ["SmolLM2 135M", "smol", 455.55, 441.59, 427.11, 441.85],
          ["Qwen2.5 0.5B", "qwen05", 373.97, 360.03, 360.41, 364.56],
          ["Qwen3 1.7B", "qwen17", 244.44, 237.13, 235.96, 246.26],
        ]
          .map(([title, key, ...values]) => {
            const [a, b] = values.slice(statistic.selectedIndex * 2);
            return section(
              title,
              stats([
                ["Baseline", a.toFixed(2)],
                ["Tuning trial", b.toFixed(2)],
                ["Change", ((b / a - 1) * 100).toFixed(1) + "%"],
              ]) +
                terminal(
                  `./setup.sh ${key}\npython3 reference_bench.py ${key}\npython3 reference_bench.py ${key} --reverse`,
                ),
            );
          })
          .join("");
      };
      statistic.onchange();
    }
    if (page === "downloads") {
      const category = el("category"),
        pick = el("package");
      pick.onchange = () => {
        const [key, size, title, group] = downloadOptions.find((row) => row[0] === pick.value);
        const action = `./setup.sh downloads ${group === "Files" ? "--files " : ""}${key}`;
        const note =
          group === "Hardware"
            ? "Inspect AMD devices locally without changing drivers."
            : title.includes("reference")
              ? 'Download weights only below, or use the HIP setup and launch commands. <a href="#reference">Compare baseline and tuning →</a>'
              : group === "Files"
                ? "One file only. A shard may require other files."
                : group === "Engines"
                  ? "Caches archives without building the engine."
                  : "Downloads model files only. Engine setup is separate.";
        el("selection").innerHTML =
          `<p style="overflow-wrap:anywhere"><b>${size}</b> · ${title}</p><p>${note}</p>` +
          terminal(action) +
          (group === "Models" && title.includes("reference")
            ? `<b>Set up and run on the RX 9070 XT</b>` + terminal(`./setup.sh ${key}\n./run.sh ${key}`)
            : "");
      };
      category.onchange = () => {
        pick.replaceChildren(
          ...downloadOptions
            .filter((row) => row[3] === category.value)
            .map(([key, size, title]) => new Option(`${size} · ${title.split("/").pop()}`, key)),
        );
        pick.onchange();
      };
      category.onchange();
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
  ...current05.map(([id,name,,,size,format]) => ["models/" + id, name, format + " " + size]),
  ["downloads", "Linux desktop installers", "RC2 0.5 DEB RPM Arch AppImage tar.gz run LAN RF Connect"],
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
