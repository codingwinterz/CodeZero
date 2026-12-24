// Copies the numbers in backend/benchmarks/eval_results.json into the UI, README and docs,
// and the highway points used by the offline map outline.
// Runs before every build. With --check it changes nothing and fails if anything is out of date.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const results = JSON.parse(readFileSync(resolve(root, "backend/benchmarks/eval_results.json"), "utf8"));
const { meta } = results;
const { realistic_routing: real, ...s } = results.summary;

const pct = (n) => `${n.toFixed(1)}%`;
const lat = s.latency_end_to_end;
const conf = s.rule_conformance;
const { nearest, second_in_file_order: second, nearest_with_ct_and_icu: nearestCapable } = conf.strategies;
const share = (r) => `${r.conforming}/${conf.critical_incidents} (${pct(r.rate_pct)}), ${r.mean_drive_min.toFixed(1)} min mean drive`;
const triage = s.triage_fidelity;
const ext = s.extrication;
const clarity = s.speech_clarity_fallback;

const rows = [
  ["**Rule-conformance: router** (critical cases sent to a hospital listed with CT and an open ICU bed)", share(conf.strategies.router), "Synthetic and partly circular: the router and the check share the CT/ICU rule on the same 6 hospitals. Not clinical evidence"],
  ["Baseline: nearest facility", share(nearest), "The nearest facility in both demo corridors is a clinic with no CT"],
  ["Baseline: 2nd hospital in file order", share(second), "The 2nd entry in both demo files is the apex centre, so a fixed pick does as well as the router"],
  ["Baseline: nearest with CT and ICU", share(nearestCapable), "Conforms by definition. This dataset cannot show the router is better"],
  ["Critical cases tagged below CRITICAL", `${triage.under_triaged_count}/${triage.ground_truth_critical_incidents} (${pct(triage.under_triage_rate_pct)})`, "Test phrases use the vocabulary the rules know"],
  ["Non-critical cases sent to a TPL-1 centre", `${triage.non_critical_routed_to_tpl1}/${triage.non_critical_total}`, "In both demo corridors the TPL-1 centre is also the nearest hospital with CT and ICU. Minor cases still skip a nearer clinic"],
  ["Extrication trigger", `${pct(ext.sensitivity_pct)} sensitivity, ${pct(ext.specificity_pct)} specificity`, "Circular: the label and the rule are both \"heavy truck\""],
  [`Low-clarity fallback (below ${clarity.threshold_ratio * 100}%)`, `${pct(clarity.cohort_d_fallback_rate_pct)} triggered, ${pct(clarity.cohorts_abc_false_fallback_rate_pct)} false`, "Shows the threshold is wired correctly, not that it is the right threshold"],
  ["eDAR fields filled", `${s.edar.fields_populated}/${s.edar.fields_possible}`, "Filled, not checked for accuracy"],
  ["Est. manual entry per report", `~${s.edar.assumed_manual_entry_min} min`, "Assumption, not measured. Not a saving shown by this test"],
  ["Rule evaluation time", `${lat.mean_ms.toFixed(2)} ms mean, ${lat.p95_ms.toFixed(2)} ms p95`, `Run on ${meta.generated_at_ist.slice(0, 10)}. In-process only; no network, speech or people. Varies by machine`],
];
const table = [
  `${s.total_incidents_evaluated} synthetic incidents, seed ${meta.seed}. These check that the rules do what we wrote. They are not clinical or field results.`,
  "",
  "| Metric | Result | What it does and does not show |",
  "|---|---|---|",
  ...rows.map((r) => `| ${r.join(" | ")} |`),
].join("\n");

// Second table: real hospital locations, with every case where the router differs from a baseline.
const NAMES = {
  router: "**Router**",
  nearest: "Nearest",
  second_in_file_order: "2nd in file order",
  nearest_with_ct_and_icu: "Nearest with CT and ICU",
  nearest_with_what_patient_needs: "Nearest with what this patient needs",
  random_capable: "Random capable (exact average)",
};
const PATIENTS = Object.keys(real.by_patient);
const min = (n) => `${n.toFixed(1)} min`;
const pick = (p) => `${p.name}, ${p.tier}, ${min(p.drive_min)}, ${p.match ? "match" : "no match"}`;

// Cases at one scene with the same two picks become one row.
function differenceRows(baseline) {
  const groups = new Map();
  for (const c of results.realistic_routing_cases) {
    const [r, b] = [c.picks.router, c.picks[baseline]];
    if (r.hospital_id === b.hospital_id) continue;
    const key = [c.scene_id, pick(r), pick(b)].join(" | ");
    groups.set(key, [...(groups.get(key) ?? []), c.patient]);
  }
  return [...groups].map(([key, patients]) => {
    const [scene, router, base] = key.split(" | ");
    return `| ${scene} | ${patients.join(", ")} | ${router} | ${base} |`;
  });
}

function differenceSummary(baseline) {
  const d = real.router_differs_from[baseline];
  const n = d.match_gained.length + d.match_lost.length + d.same_match_longer_drive.length + d.same_match_not_longer.length;
  if (n === 0) return `- **vs ${NAMES[baseline]}:** the router tied, picking the same hospital in every case.`;
  return `- **vs ${NAMES[baseline]}:** differs in ${n} of ${real.cases} cases. It gains a match in ${d.match_gained.length} and loses one in ${d.match_lost.length}. In ${d.same_match_longer_drive.length} it drives longer for the same match result${d.same_match_longer_drive.length ? ` (${min(d.mean_extra_min_when_longer_for_same_match)} more on average)` : ""}, and in ${d.same_match_not_longer.length} it gets the same result with no longer drive.`;
}

const simple = real.strategies.nearest_with_what_patient_needs;
const router = real.strategies.router;
const direct = real.direct_cases;
const verdict = `**The router is not more accurate than the simple rule "nearest hospital with what this patient needs".** It matches ${router.matched}/${real.cases} against ${simple.matched}/${real.cases}. In the ${direct.cases} cases where the router goes straight to its final hospital, it drives ${min(direct.router)} on average against ${min(direct.nearest_with_what_patient_needs)} for the simple rule. Its overall mean in the table also counts short first stops in the other ${real.cases - direct.cases}. What the router adds is the explained decision and the bypass limit, not accuracy over that rule.`;
const rungs = real.router_rungs;
const cover = real.case_coverage;
const tpl1 = real.farther_tpl1;
const realistic = (full) => [
  "",
  `#### Realistic set: ${real.hospitals} real hospitals, ${real.scenes} highway points, ${PATIENTS.length} patient types (${real.cases} cases)`,
  "",
  `Locations are real. Capabilities are **${real.capability_status}**: we assigned them, and no hospital supplied or checked them. "Capability match" means the first hospital is listed with CT and an open ICU bed, plus neurosurgery or a blood bank when that patient needs it. Drive times assume no traffic. This is not clinical evidence.`,
  "",
  "| Strategy | Capability match | Mean drive |",
  "|---|---|---|",
  ...Object.entries(real.strategies).map(([k, r]) => `| ${NAMES[k]} | ${r.matched}/${real.cases} (${pct(r.match_rate_pct)}) | ${min(r.mean_drive_min)} |`),
  "",
  verdict,
  "",
  "Read this with care:",
  "",
  "- **The match rate is mostly built in.** The router rules out hospitals using the same listed capabilities this check reads. It can only miss when no hospital within the bypass limit has everything the patient needs.",
  `- **The patient's needs changed the choice in ${real.scenes - real.scenes_with_one_router_pick_for_all_patients} of ${real.scenes} scenes.** In the others, all ${PATIENTS.length} patient types went to the same hospital.`,
  `- **Case types covered:** the nearest hospital with CT and ICU lacks a needed service in ${cover.nearest_capable_lacks_a_needed_service} cases, and the nearest hospital of all has CT and ICU in ${cover.nearest_hospital_is_capable}. A TPL-2 is the nearest with everything needed in ${cover.nearest_match_is_tpl2_with_a_farther_tpl1}. Of those, the TPL-1 was past the bypass limit in ${tpl1.beyond_limit}. In the rest, the router chose a farther TPL-1 ${tpl1.chosen} times (at most ${min(tpl1.largest_extra_min_when_chosen ?? 0)} further) and did not ${tpl1.not_chosen} times (at least ${min(tpl1.smallest_extra_min_when_not_chosen ?? 0)} further).`,
  `- **Which rule decided:** a hospital with everything needed in ${rungs.BEST_CAPABLE_WITHIN_LIMIT} cases, the nearest hospital with CT and ICU but missing something in ${rungs.PARTIAL_MATCH_WITHIN_LIMIT}, the nearest facility first and then a transfer in ${rungs.MAX_BYPASS_EXCEEDED}, and "call 108" in ${rungs.NO_CAPABLE_FACILITY}. Only the first stop is scored.${rungs.PARTIAL_MATCH_WITHIN_LIMIT ? "" : " This set never uses the second rule, so these results say nothing about it. Only unit tests cover it."}`,
  "",
  "Where the router differs:",
  "",
  ...Object.keys(real.router_differs_from).map(differenceSummary),
  "",
  'Every case where the router and **nearest with what this patient needs** differ. "No match" reflects the capabilities we made up, not the real hospital:',
  "",
  `| Scene | Patients | Router | ${NAMES.nearest_with_what_patient_needs} |`,
  "|---|---|---|---|",
  ...differenceRows("nearest_with_what_patient_needs"),
  ...(full
    ? [
        "",
        "Capability match by patient type:",
        "",
        `| Strategy | ${PATIENTS.join(" | ")} |`,
        `|---|${PATIENTS.map(() => "---|").join("")}`,
        ...Object.keys(real.strategies).map((k) => `| ${NAMES[k]} | ${PATIENTS.map((p) => pct(real.by_patient[p][k].match_rate_pct)).join(" | ")} |`),
        ...["nearest_with_ct_and_icu", "nearest", "second_in_file_order"].flatMap((b) => [
          "",
          `Every case where the router and **${NAMES[b]}** differ:`,
          "",
          `| Scene | Patients | Router | ${NAMES[b]} |`,
          "|---|---|---|---|",
          ...differenceRows(b),
        ]),
      ]
    : ["", "The other differences are listed in [`docs/FAILURE_MODES.md`](docs/FAILURE_MODES.md)."]),
].join("\n");

const START = "<!-- metrics:start (generated by frontend/scripts/sync-metrics.mjs) -->";
const END = "<!-- metrics:end -->";

function withTable(text, path) {
  const a = text.indexOf(START);
  const b = text.indexOf(END);
  if (a < 0 || b < a) throw new Error(`${path}: metrics markers not found`);
  return `${text.slice(0, a)}${START}\n${table}\n${realistic(path !== "README.md")}\n${text.slice(b)}`;
}

const ts = `// Generated by scripts/sync-metrics.mjs from backend/benchmarks/eval_results.json. Do not edit.
export const BENCHMARK = ${JSON.stringify({ meta, summary: s }, null, 2)};
`;

// Offline map outline. Only road points and place positions are copied, never the made-up hospital capabilities.
const { corridors } = JSON.parse(readFileSync(resolve(root, "backend/benchmarks/hospitals_realistic.json"), "utf8"));
const at = (p) => [p.latitude, p.longitude];
// Each town is placed at a hospital in it, so labels are approximate.
const TOWNS = {
  "NH-48_CHENNAI": { Kancheepuram: "NH48-R02", Sriperumbudur: "NH48-R10", Poonamallee: "NH48-R05", Chennai: "NH48-R09" },
  "NH-16_ODISHA": { Tangi: "NH16-R05", Khordha: "NH16-R09", Bhubaneswar: "NH16-R06", Cuttack: "NH16-R01" },
};
const outline = Object.entries(corridors).map(([id, c]) => ({
  road: id.split("_")[0],
  points: c.scenes.map(at),
  places: Object.entries(TOWNS[id]).map(([name, hospital]) => ({
    name,
    at: at(c.hospitals.find((h) => h.hospital_id === hospital)),
  })),
}));
const corridorsTs = `// Generated by scripts/sync-metrics.mjs from backend/benchmarks/hospitals_realistic.json. Do not edit.
// Points on each highway about 6 to 12 km apart, (c) OpenStreetMap contributors, ODbL. A rough outline, not a road map.
export const CORRIDOR_OUTLINES: { road: string; points: [number, number][]; places: { name: string; at: [number, number] }[] }[] = ${JSON.stringify(outline, null, 2)};
`;

const lf = (text) => text.replace(/\r\n/g, "\n");
const check = process.argv.includes("--check");
const stale = [];
for (const [path, render] of [
  ["frontend/src/generated/metrics.ts", () => ts],
  ["frontend/src/generated/corridors.ts", () => corridorsTs],
  ["README.md", withTable],
  ["docs/FAILURE_MODES.md", withTable],
]) {
  const full = resolve(root, path);
  let current = "";
  try {
    current = lf(readFileSync(full, "utf8"));
  } catch (err) {
    if (err.code !== "ENOENT") throw err;
  }
  const next = render(current, path);
  if (next === current) continue;
  stale.push(path);
  if (!check) {
    mkdirSync(dirname(full), { recursive: true });
    writeFileSync(full, next);
  }
}
if (check && stale.length) {
  console.error(`Out of date with eval_results.json: ${stale.join(", ")}. Run: npm run metrics`);
  process.exit(1);
}
console.log(check ? "Metrics match eval_results.json." : `Metrics synced${stale.length ? `: ${stale.join(", ")}` : ", nothing changed"}.`);
