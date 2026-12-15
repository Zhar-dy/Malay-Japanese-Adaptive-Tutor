// RAG & Level Inspector (Phase 3C): everything behind one tutor turn, in five tabs.
// turn = { data: the practice response, raw: the saved log turn (prompt, raw output) or null,
//          rawError: true if the log could not be read }
import { el, lastHealth } from "./common.js";
import { T } from "./strings.js";

const E = T.evaluate;
const TABS = ["sources", "level", "scaffold", "system", "raw"];
let active = "sources";

function kv(rows) {
  const table = el("table", "kv");
  for (const [key, value] of rows) {
    const tr = el("tr");
    tr.append(el("th", null, key), el("td", null, value === null || value === undefined || value === "" ? "—" : String(value)));
    table.append(tr);
  }
  return table;
}

function section(title, ...children) {
  const box = el("section", "insp-section");
  box.append(el("h3", null, title), ...children);
  return box;
}

// ---- Sources ----

function sourcesTab({ data }) {
  const r = data.retrieval || {};
  const nodes = [kv([
    [E.query, r.query],
    [E.grammarPoints, (r.grammar_points || []).join(" · ") || E.none],
    [E.levelFilter, `${(r.level_filter || []).join(", ")} (${r.level_mode ?? ""}) · top-k ${r.top_k ?? ""}`],
  ])];
  for (const s of data.sources) {
    const card = el("div", "insp-source");
    card.append(el("div", "insp-source-head",
      `${s.ref} · ${s.jlpt_level} · ${s.pattern ?? ""} · cos ${s.score.toFixed(3)}`));
    card.append(el("small", null, s.chunk_id));
    card.append(el("pre", null, s.text));
    if (s.source_url) {
      const link = el("a", null, s.source_url);
      link.href = s.source_url;
      link.target = "_blank";
      link.rel = "noopener";
      card.append(link);
    }
    nodes.push(card);
  }
  return nodes;
}

// ---- Level ----

const round3 = (x) => (typeof x === "number" ? x.toFixed(3) : x);

function bars(estimate) {
  if (!estimate.available) return el("p", "warning", E.unavailable(estimate.reason));
  const box = el("div", "bars");
  for (const [level, p] of Object.entries(estimate.probs)) {
    const row = el("div", `bar-row${level === estimate.label ? " top" : ""}`);
    const track = el("span", "bar-track");
    const fill = el("span", "bar-fill");
    fill.style.width = `${(p * 100).toFixed(1)}%`;
    track.append(fill);
    row.append(el("span", "bar-label", level), track, el("span", "bar-value", `${(p * 100).toFixed(1)}%`));
    box.append(row);
  }
  return box;
}

function levelTab({ data }) {
  const est = data.level_estimate || {};
  const nodes = [];
  if (est.learner_input) nodes.push(section(`${E.learnerLevel}: ${est.learner_input.label ?? "—"}`, bars(est.learner_input)));
  nodes.push(est.tutor_output
    ? section(`${E.tutorLevel}: ${est.tutor_output.label ?? "—"}`, bars(est.tutor_output))
    : section(E.tutorLevel, el("small", null, E.tutorLevelLater)));
  if (data.warnings.includes("tutor_output_above_learner_level")) nodes.push(el("p", "warning", E.aboveLevel));
  const any = est.learner_input?.available ? est.learner_input : est.tutor_output;
  if (any?.available) {
    const m = any.model || {};
    nodes.push(section(E.classifierModel, kv([
      ["base", m.base], ["trained on", m.trained_on], ["trained", m.trained_date],
      ["test agreement", round3(m.test_agreement)], ["test macro-F1", round3(m.test_macro_f1)],
    ])), el("small", "note", any.note));
  }
  return nodes;
}

// ---- Scaffold ----

function scaffoldTab({ data }) {
  const v = data.verdict, g = data.guard;
  return [
    kv([
      ["tier", `${data.tier} · ${data.tier_label ?? "—"}`],
      ["Bloom", data.bloom],
      ["status", data.status],
      ["attempt_is_correct", v.attempt_is_correct],
      ["judged_by", v.judged_by],
      ["error_focus", v.error_focus],
      ["llm_said_correct", v.llm_said_correct],
      ["generated_by", data.generated_by],
    ]),
    section("leak guard", kv([
      ["leak_checked", g.leak_checked], ["leak_detected", g.leak_detected],
      ["matched_pattern", g.matched_pattern], ["regenerated", g.regenerated], ["replaced", g.replaced],
    ])),
  ];
}

// ---- System ----

function systemTab({ data }) {
  const models = Object.entries(lastHealth?.ollama?.models || {})
    .map(([name, m]) => [name, m.digest ? m.digest.slice(0, 12) : (m.installed ? "installed" : "missing")]);
  const timing = Object.entries(data.timing_ms || {}).map(([k, ms]) => [`${k} (ms)`, ms]);
  return [
    kv([
      ["LLM", data.model],
      ["LLM digest", data.model_digest ? data.model_digest.slice(0, 12) : null],
      ["seed", data.seed],
      ["eval_count", data.eval_count],
      ["prompt_eval_count", data.prompt_eval_count],
      ["truncated", data.truncated],
      ["romaji engine", data.sentence?.romaji_engine],
      ["warnings", data.warnings.join(" · ") || E.none],
    ]),
    section("timing", kv(timing)),
    section("Ollama models (/api/health)", kv(models)),
  ];
}

// ---- Raw ----

function rawTab({ raw, rawError }) {
  if (rawError) return [el("p", "warning", E.rawFailed)];
  if (!raw?.prompt?.length) return [el("p", null, E.noRaw)]; // deterministic turn: no model call
  const prompt = el("details", "raw-box");
  prompt.append(el("summary", null, E.prompt));
  for (const m of raw.prompt) {
    prompt.append(el("div", "raw-role", m.role), el("pre", null, m.content));
  }
  const output = el("details", "raw-box");
  output.append(el("summary", null, E.rawOutput), el("pre", null, raw.raw_output ?? ""));
  return [prompt, output];
}

const RENDER = { sources: sourcesTab, level: levelTab, scaffold: scaffoldTab, system: systemTab, raw: rawTab };

export function renderInspector(turn) {
  const tabs = document.getElementById("inspector-tabs");
  const body = document.getElementById("inspector-body");
  tabs.replaceChildren(...TABS.map((name) => {
    const button = el("button", "tab", E.tabs[name]);
    button.type = "button";
    button.setAttribute("role", "tab");
    button.setAttribute("aria-selected", String(name === active));
    button.addEventListener("click", () => { active = name; renderInspector(turn); });
    return button;
  }));
  body.replaceChildren(...(turn ? RENDER[active](turn) : [el("p", "muted", E.noTurn)]));
}
