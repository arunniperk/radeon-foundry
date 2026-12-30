const gpuCatalogue = `gfx1030	desktop	16	6950 XT
gfx1030	desktop	16	6900 XT
gfx1030	desktop	16	6800 XT
gfx1030	desktop	16	6800
gfx1030	desktop	16	6800 3456SP
gfx1031	desktop	12	6750 XT
gfx1031	desktop	12	6750 GRE
gfx1031	desktop	10	6750 GRE
gfx1031	desktop	12	6700 XT
gfx1031	desktop	10	6700
gfx1032	desktop	8	6650 XT
gfx1032	desktop	8	6600 XT
gfx1032	desktop	8	6600
gfx1031	mobile	12	6850M XT
gfx1031	mobile	12	6800M
gfx1031	mobile	10	6700M
gfx1032	mobile	8	6650M XT
gfx1032	mobile	8	6650M
gfx1032	mobile	8	6600M
gfx1032	mobile	8	6800S
gfx1032	mobile	8	6700S
gfx1100	desktop	24	7900 XTX
gfx1100	desktop	20	7900 XT
gfx1100	desktop	16	7900 GRE
gfx1101	desktop	16	7800 XT
gfx1101	desktop	12	7700 XT
gfx1101	desktop	16	7700
gfx1102	desktop	16	7600 XT
gfx1102	desktop	8	7650 GRE
gfx1102	desktop	8	7600
gfx1100	mobile	16	7900M
gfx1101	mobile	12	7800M
gfx1102	mobile	8	7700S
gfx1102	mobile	8	7600S
gfx1102	mobile	8	7600M XT
gfx1102	mobile	8	7600M
gfx1201	desktop	16	9070 XT
gfx1201	desktop	16	9070
gfx1201	desktop	12	9070 GRE
gfx1200	desktop	16	9060 XT
gfx1200	desktop	8	9060 XT
gfx1200	desktop	16	9060 XT LP
gfx1200	desktop	8	9060`
  .split("\n")
  .map((line) => {
    const [gfx, form, memory, name] = line.split("\t");
    return { gpu: `RX ${name}`, gfx, form, memory: +memory };
  });
// Add reviewed, consented summaries only. One group = one exact protocol, model,
// quantization, engine build, context, placement, cache, sampling and load.
const reviewedGroups = [];
function rankGroup({ profile, configuration, entries }) {
  if (!profile || !configuration || !entries.length) throw Error("Missing comparison details");
  const seen = new Set();
  const ranked = entries
    .map(({ gpu, memory, contributor, report, passed, rates, peaks }) => {
      const card = gpuCatalogue.find((c) => c.gpu === gpu && c.memory === memory);
      const key = JSON.stringify([contributor.trim().toLowerCase(), gpu, memory]);
      if (
        !card ||
        !contributor.trim() ||
        !Array.isArray(rates) ||
        !Array.isArray(peaks) ||
        seen.has(key) ||
        passed !== true ||
        !/^https:\/\/github\.com\/arunniperk\/radeon-foundry\/(issues|discussions)\/\d+(#[-\w]+)?$/.test(
          report,
        ) ||
        rates.length < 3 ||
        rates.length !== peaks.length ||
        ![...rates, ...peaks].every((x) => Number.isFinite(x) && x > 0)
      )
        throw Error("Invalid or duplicate report");
      seen.add(key);
      const sorted = [...rates].sort((a, b) => a - b),
        i = Math.floor(sorted.length / 2);
      return {
        ...card,
        profile,
        configuration,
        contributor,
        report,
        runs: rates.length,
        peak: Math.max(...peaks),
        rate: (sorted[i] + sorted[sorted.length - 1 - i]) / 2,
      };
    })
    .sort((a, b) => b.rate - a.rate);
  ranked.forEach((r, i) => (r.rank = i && r.rate === ranked[i - 1].rate ? ranked[i - 1].rank : i + 1));
  return ranked;
}
function reviewedRanks(groups) {
  const keys = new Set();
  return groups.flatMap((group) => {
    const id = JSON.stringify([group.profile, group.configuration]);
    if (keys.has(id)) throw Error("Duplicate comparison group");
    keys.add(id);
    return rankGroup(group);
  });
}
const boardRanks = reviewedRanks(reviewedGroups);
function mountBoard(key) {
  const escape = (s) => String(s).replace(/[&<>"']/g, (x) => `&#${x.charCodeAt(0)};`);
  const ranked = boardRanks;
  const local = gpuCatalogue.find((c) => c.gpu === "RX 9070 XT");
  const references = models.map(([id, profile, engine, , rate]) => ({
    ...local,
    profile,
    engine,
    id,
    rate,
    peak: desktopStats[id][0],
    power: desktopStats[id][1],
  }));
  const cards = gpuCatalogue.map((c) => ({
    ...c,
    status: ranked.some((r) => r.gpu === c.gpu && r.memory === c.memory)
      ? "Community reviewed"
      : c === local
        ? "Maintainer tested"
        : "Awaiting test",
  }));
  const tested = cards.filter((c) => c.status !== "Awaiting test").length;
  const modes = { community: "Community", references: "Desktop references", coverage: "GPU coverage" };
  const mode = Object.hasOwn(modes, key) ? key : ranked.length ? "community" : "references",
    coverage = mode === "coverage",
    community = mode === "community";
  const data = coverage ? cards : community ? ranked : references;
  const options = (values) => values.map((x) => `<option>${escape(x)}</option>`).join("");
  const groupField = coverage ? "status" : "profile";
  const columns = coverage
    ? ["Graphics card", "GFX target", "Type", "VRAM", "Evidence"]
    : community
      ? ["Rank", "GPU · Contributor", "Median tok/s", "Peak MiB", "Runs", "Evidence"]
      : ["Model · Engine", "Decode tok/s", "Peak MiB", "Mean W", "Profile"];
  el("board").innerHTML =
    `<div class="board-intro"><p>${ranked.length ? `${ranked.length} reviewed community results.` : "No independent results have qualified yet."} ${tested} of ${cards.length} GPU configurations tested. <a href="#gpu-testing">Help test your Radeon →</a></p><div class="coverage-meter" aria-hidden="true">${cards.map((c) => `<i class="${c.status === "Awaiting test" ? "" : "tested"}"></i>`).join("")}</div></div>
 <div class="board-nav">${Object.entries(modes)
   .map(
     ([id, title], i) =>
       `<a href="#leaderboard/${id}" ${mode === id ? 'aria-current="page"' : ""}>${title} <span>${[ranked, references, cards][i].length}</span></a>`,
   )
   .join("")}</div>
 <p>${coverage ? "Search by GPU, GFX target, memory or form factor. Each memory variant needs its own test." : community ? "Ranked by median decode speed within matching configurations. Filters preserve the original ranks." : "RX 9070 XT · 16 GB · Linux. Seven unranked single runs with the desktop active. Peak memory and mean power include startup and cleanup."}</p>
 <div class="board-controls" ${data.length ? "" : "hidden"}><label>Search<input type="search" id="board-search" placeholder="${coverage ? "Try 9060 XT, mobile or gfx1201" : "Model, GPU or engine"}"></label>
 <label>${coverage ? "Evidence" : "Model"}<select id="board-filter"><option value="">${coverage ? "All statuses" : "All models"}</option>${options([...new Set(data.map((r) => r[groupField]))].sort())}</select></label>
 <label>Sort by<select id="board-sort">${options(coverage ? ["Newest family", "VRAM: high to low", "GPU name"] : community ? ["Rank", "Lowest peak VRAM", "Most launches"] : ["Fastest decode", "Lowest peak VRAM", "Lowest power"])}</select></label><button id="board-reset">Reset</button></div>
 <div id="board-count" role="status"></div><div id="board-list"></div>
 <div class="board-links"><a href="${repo}/blob/main/docs/LEADERBOARD.md">Ranking rules ↗</a><a href="#gpu-testing">Run the 512-token test →</a><a href="${repo}/issues/new?template=benchmark.md">Submit a 1,024-token run ↗</a></div>
 ${section("How ranking works", `<p>Submit at least three separate launches with identical settings and passing checks. We rank the median decode rate and show the highest board memory use. Equal medians share a rank. Reports remain self-reported until independently reproduced. Each contributor has one current entry per GPU configuration in each group.</p><p>We review reports manually and separate the fixed Qwen3 HIP reference test from 1,024-token coding runs. Different builds, settings and workloads have separate rankings. Adaptive tests, diagnostics and single runs stay outside the rankings.</p><a href="${repo}/discussions/2">Share a reviewed reference test ↗</a> · <a href="${doc}PLAN.md#desktop-stability-checks">Desktop evidence ↗</a>`)} `;
  const query = el("board-search"),
    filter = el("board-filter"),
    sort = el("board-sort");
  function update() {
    const matches = data.filter(
      (r) =>
        (!filter.value || r[groupField] === filter.value) &&
        query.value
          .toLowerCase()
          .trim()
          .split(/\s+/)
          .every((t) =>
            [r.profile, r.engine, r.gpu, r.gfx, r.form, r.memory + " GB", r.contributor, r.configuration]
              .join(" ")
              .toLowerCase()
              .includes(t),
          ),
    );
    const index = sort.selectedIndex;
    matches.sort((a, b) =>
      coverage
        ? [b.gfx.localeCompare(a.gfx), b.memory - a.memory, a.gpu.localeCompare(b.gpu)][index]
        : [b.rate - a.rate, a.peak - b.peak, community ? b.runs - a.runs : a.power - b.power][index],
    );
    el("board-count").textContent = data.length
      ? `${matches.length} of ${data.length} ${coverage ? "configurations" : "results"}`
      : "";
    const cell = (v, i) => `<td data-label="${columns[i]}">${v}</td>`;
    const peak = Math.max(...data.map((r) => r.rate || 0));
    function row(r) {
      const gpu = `<b>${escape(r.gpu)}</b>`;
      const speed = `<span class="speed">${r.rate?.toFixed(2)}<i style="width:${(100 * r.rate) / peak}%"></i></span>`;
      const values = coverage
        ? [
            gpu,
            r.gfx,
            r.form,
            `${r.memory} GB`,
            r.status === "Awaiting test"
              ? '<a href="#gpu-testing">Awaiting test →</a>'
              : `<a href="#leaderboard/${r.status === "Maintainer tested" ? "references" : "community"}">${r.status} →</a>`,
          ]
        : community
          ? [
              `#${r.rank}`,
              `${gpu} · ${r.memory} GB<small>${escape(r.contributor)}</small>`,
              r.rate.toFixed(2),
              r.peak,
              r.runs,
              `<a href="${escape(r.report)}">Report ↗</a>`,
            ]
          : [
              `<b>${escape(r.profile)}</b><small>${escape(r.engine)}</small>`,
              speed,
              r.peak.toLocaleString("en-US"),
              r.power.toFixed(2),
              `<a href="#models/${r.id}">Settings →</a>`,
            ];
      return `<tr>${values.map(cell).join("")}</tr>`;
    }
    const table = (rows, caption) =>
      `<table aria-label="${escape(caption)}"><thead><tr>${columns.map((c) => `<th scope="col">${c}</th>`).join("")}</tr></thead><tbody>${rows.map(row).join("")}</tbody></table>`;
    el("board-list").innerHTML = !matches.length
      ? `<div class="board-empty"><h3>${data.length ? "No matches" : "Be the first to submit a result"}</h3><p>${data.length ? "Try a shorter search or reset the filters." : "Run the fixed Qwen3 1.7B test on Linux. You’ll need a compatible HIP server and a 1.28 GB model. Review your report before sharing it."}</p>${data.length ? "" : '<a href="#gpu-testing">Get testing instructions →</a> · <a href="#leaderboard/references">View desktop references →</a>'}</div>`
      : community
        ? reviewedGroups
            .map((g) => {
              const rows = matches.filter(
                (r) => r.configuration === g.configuration && r.profile === g.profile,
              );
              return rows.length
                ? `<h3>${escape(g.profile)}</h3><p>${escape(g.configuration)}</p>${table(rows, g.profile)}`
                : "";
            })
            .join("")
        : table(matches, modes[mode]);
  }
  query.oninput = filter.onchange = sort.onchange = update;
  el("board-reset").onclick = () => {
    query.value = "";
    filter.selectedIndex = sort.selectedIndex = 0;
    update();
    query.focus();
  };
  update();
}
