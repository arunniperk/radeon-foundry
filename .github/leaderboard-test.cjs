// Run from the Pages root: node .github/leaderboard-test.cjs
const assert = require("node:assert/strict");
const source = require("node:fs").readFileSync("leaderboard.js", "utf8");
const { gpuCatalogue, reviewedRanks } = new Function(source + "\nreturn {gpuCatalogue,reviewedRanks}")();
assert.equal(gpuCatalogue.length, 43);
assert.equal(new Set(gpuCatalogue.map((c) => c.gpu + c.memory)).size, 43);
const sample = {
  gpu: "RX 9070",
  memory: 16,
  contributor: "fixture",
  report: "https://github.com/arunniperk/radeon-foundry/discussions/2",
  passed: true,
  rates: [200, 1, 70],
  peaks: [1500, 1700, 1600],
};
const group = {
  profile: "test",
  configuration: "test settings",
  entries: [
    sample,
    { ...sample, contributor: "second", rates: [80, 120, 60, 40], peaks: [1500, 1700, 1600, 1670] },
    { ...sample, contributor: "third", rates: [20, 40, 1] },
  ],
};
const results = reviewedRanks([group, { ...group, configuration: "separate", entries: [sample] }]);
assert.deepEqual(
  results.map((r) => [r.rank, r.rate, r.peak]),
  [
    [1, 70, 1700],
    [1, 70, 1700],
    [3, 20, 1700],
    [1, 70, 1700],
  ],
);
for (const change of [
  { passed: false },
  { report: "invalid" },
  { memory: 8 },
  { rates: [1, 2], peaks: [1, 2] },
  { peaks: [1, 2] },
  { rates: [1, 0, 3] },
  { rates: [1, NaN, 3] },
])
  assert.throws(() => reviewedRanks([{ ...group, entries: [{ ...sample, ...change }] }]));
assert.throws(() => reviewedRanks([group, group]));
assert.throws(() => reviewedRanks([{ ...group, entries: [sample, { ...sample, contributor: "FIXTURE" }] }]));
console.log("Coverage, grouping, ties, medians, peaks and invalid reports passed.");
