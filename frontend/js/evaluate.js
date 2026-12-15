// Lecturer Evaluation Mode (Phase 3C): run each evaluation case tier by tier with the
// fixed seed, and inspect the sources, level estimates, scaffold state and raw prompt.
import * as api from "./api.js";
import { $, el, initPage, learnerBubble, showError, startTimer, tutorBubble } from "./common.js";
import { renderInspector } from "./inspector.js";
import { caseReport, printPages } from "./report.js";
import { T } from "./strings.js";

const E = T.evaluate;

const state = {
  cases: [],
  config: null,       // /api/eval/config: seed, learner_level, top_k, level_mode
  caseId: null,
  itemId: null,
  status: "new",      // "new" until Tier 1 runs, then the item status
  tier: 0,
  turns: [],          // [{ data, raw, rawError, ms, node, event, learnerText }]
  selected: null,     // index into turns shown in the inspector
  busy: false,
  replay: null,       // a saved run (Replay): turns come from the file, the model is not called
  replayNext: 0,      // index of the next saved turn to show
};

const currentCase = () => state.cases.find((c) => c.id === state.caseId);
const ended = () => state.status === "solved" || state.status === "revealed";

// ---- Case list and case detail ----

function caseNumber(id) {
  return id.replace("case-", "");
}

function renderCaseList() {
  $("case-list").replaceChildren(...state.cases.map((c) => {
    const li = el("li");
    const button = el("button", "case-btn");
    button.type = "button";
    button.setAttribute("aria-current", String(c.id === state.caseId));
    button.disabled = state.busy;
    button.append(el("span", "case-no", caseNumber(c.id)), el("span", "case-title", c.title));
    const meta = el("small", "case-meta", c.error_category);
    if (c.review_status === "DRAFT") meta.append(" ", el("span", "draft", E.draft));
    button.append(meta);
    button.addEventListener("click", () => selectCase(c.id));
    li.append(button);
    return li;
  }));
}

function detailRow(label, value, lang) {
  const row = el("div", "detail-row");
  const v = el("dd", null, value);
  if (lang) v.lang = lang;
  row.append(el("dt", null, label), v);
  return row;
}

function renderCaseDetail() {
  const c = currentCase();
  const box = $("case-detail");
  if (!c) {
    box.replaceChildren(el("p", "muted-center", E.pickCase));
    return;
  }
  const head = el("div", "case-head");
  head.append(el("h2", null, `Kes ${caseNumber(c.id)} · ${c.title}`));
  if (c.review_status === "DRAFT") head.append(el("span", "draft", E.draft));

  const list = el("dl", "detail");
  list.append(
    detailRow(E.meaningMs, c.intended_meaning_ms),
    detailRow(E.meaningEn, c.intended_meaning_en),
    detailRow(E.learnerInput, c.learner_input_ja, "ja"),
  );
  // Reference answer: hidden until the lecturer asks for it.
  const refRow = el("div", "detail-row");
  const refValue = el("dd");
  const answers = el("span", "reference", c.accepted_answers_ja.join(" / "));
  answers.lang = "ja";
  answers.hidden = true;
  const toggle = el("button", "link-btn", E.show);
  toggle.type = "button";
  toggle.addEventListener("click", () => {
    answers.hidden = !answers.hidden;
    toggle.textContent = answers.hidden ? E.show : E.hide;
  });
  refValue.append(toggle, " ", answers);
  refRow.append(el("dt", null, E.reference), refValue);
  list.append(refRow);
  if (c.context_note) list.append(detailRow(E.note, c.context_note));
  box.replaceChildren(head, list);
}

// ---- Thread and inspector ----

function selectTurn(index) {
  state.selected = index;
  state.turns.forEach((t, i) => t.node.classList.toggle("selected", i === index));
  renderInspector(index === null ? null : state.turns[index]);
}

function addTutorTurn(data, ms, label, event, learnerText) {
  const turn = { data, raw: null, rawError: false, ms, node: tutorBubble(data, label ?? E.turnTime(ms)),
    event, learnerText };
  turn.node.classList.add("selectable");
  turn.node.tabIndex = 0;
  const index = state.turns.push(turn) - 1;
  turn.node.addEventListener("click", (e) => {
    if (!e.target.closest("button")) selectTurn(index); // chips and ▶ keep their own action
  });
  turn.node.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && e.target === turn.node) selectTurn(index);
  });
  $("eval-thread").append(turn.node);
  turn.node.scrollIntoView({ block: "nearest", behavior: "smooth" });
  return turn;
}

// The prompt and raw model output are not in the practice response; they are in the log.
async function loadRaw(turn) {
  try {
    const item = await api.practiceItem(state.itemId);
    const saved = item.turns.filter((t) => !(t.response && t.response.error));
    turn.raw = saved.at(-1) ?? null;
  } catch {
    turn.rawError = true;
  }
}

// ---- Replay: the same controls, but each step shows the next saved turn ----

function savedCase() {
  return state.replay?.cases.find((c) => c.case_id === state.caseId) ?? null;
}

function replayLeft() {
  const saved = savedCase();
  return saved && !saved.error ? saved.turns.length - state.replayNext : 0;
}

function replayStep() {
  const saved = savedCase();
  const turn = saved.turns[state.replayNext++];
  const c = currentCase();
  $("eval-thread").append(turn.event === "help"
    ? learnerBubble(E.helpBubble, true, E.lecturer)
    : learnerBubble(c.learner_input_ja, false, E.learner));
  const data = turn.response;
  state.itemId = data.item_id;
  state.status = data.status;
  state.tier = data.tier;
  const shown = addTutorTurn(data, turn.seconds * 1000, E.savedTime(turn.seconds), turn.event,
    turn.event === "help" ? null : c.learner_input_ja);
  shown.raw = turn.raw;
  selectTurn(state.turns.length - 1);
  $("eval-status").className = "";
  $("eval-status").textContent = replayLeft() ? "" : E.replayDone;
}

function showReplayCaseNote() {
  const saved = savedCase();
  const note = !state.replay || !state.caseId ? ""
    : !saved ? E.notInRun : saved.error ? E.failedInRun(saved.error) : "";
  $("eval-status").className = note ? "error" : "";
  $("eval-status").textContent = note;
}

async function setReplay(runId) {
  state.replay = null;
  if (runId) {
    try {
      state.replay = await api.evalRun(runId);
    } catch (err) {
      showError($("eval-status"), err);
      $("replay-select").value = "";
    }
  }
  $("replay-banner").hidden = !state.replay;
  $("replay-banner").textContent = state.replay ? E.replayBanner(state.replay) : "";
  document.body.classList.toggle("replaying", Boolean(state.replay));
  resetItem();
  showReplayCaseNote();
}

async function loadRuns() {
  const select = $("replay-select");
  select.replaceChildren(new Option(E.live, ""));
  try {
    const runs = await api.evalRuns();
    for (const r of runs) select.append(new Option(E.runOption(r), r.run_id));
    select.title = runs.length ? "" : E.noRuns;
  } catch {
    select.title = E.noRuns;
  }
}

function syncControls() {
  const started = state.itemId !== null;
  const has = state.caseId !== null;
  $("eval-controls").hidden = !has;
  if (state.replay) {
    const left = replayLeft();
    $("run-tier1").disabled = state.busy || started || !left;
    $("next-tier").disabled = state.busy || !started || !left;
    $("run-all").disabled = state.busy || !left;
  } else {
    $("run-tier1").disabled = state.busy || started;
    $("next-tier").disabled = state.busy || !started || ended();
    $("run-all").disabled = state.busy || ended();
  }
  $("reset").disabled = state.busy || !started;
  $("revised").disabled = state.busy || ended() || Boolean(state.replay);
  $("send-revised").disabled = state.busy || ended() || Boolean(state.replay);
  $("replay-select").disabled = state.busy;
  syncExport();
  for (const button of document.querySelectorAll(".case-btn")) button.disabled = state.busy;
}

// ---- Export and print ----

function syncExport() {
  const runId = state.replay?.run_id ?? null;
  $("export-csv").href = api.exportCsvUrl(runId);
  $("export-csv").title = runId ? E.csvRun : E.csvLive;
  $("export-json").hidden = state.itemId === null;
  if (state.itemId !== null) $("export-json").href = api.exportItemUrl(state.itemId);
  $("print-case").disabled = state.busy || !state.turns.length;
  $("print-all").disabled = state.busy || !state.replay;
  $("print-all").title = state.replay ? "" : E.printAllHint;
}

const reportMeta = () => ({ label: state.replay ? T.report.run(state.replay) : T.report.live(new Date()) });

function printCase() {
  const turns = state.turns.map((t, i) => ({
    n: i + 1, event: t.event, learnerText: t.learnerText, seconds: t.ms / 1000, data: t.data,
  }));
  printPages([caseReport(currentCase(), turns, reportMeta())]);
}

// Every case of the saved run, one per page.
function printAll() {
  const meta = reportMeta();
  printPages(state.cases.map((c) => {
    const saved = state.replay.cases.find((s) => s.case_id === c.id);
    const turns = saved && !saved.error ? saved.turns.map((t, i) => ({
      n: i + 1, event: t.event, learnerText: t.event === "help" ? null : c.learner_input_ja,
      seconds: t.seconds, data: t.response,
    })) : [];
    return caseReport(c, turns, { ...meta, missing: !saved ? E.notInRun : saved.error && E.failedInRun(saved.error) });
  }));
}

// One request: Tier 1 (start), "help" (next tier) or a revised attempt.
async function step(kind) {
  const c = currentCase();
  const revised = $("revised").value.trim();
  if (kind === "revised" && !revised) return;

  const cfg = state.config;
  const nextTier = Math.min(state.tier + 1, 3);
  const timer = startTimer($("eval-status"), (s) => E.progress(kind === "revised" ? state.tier || 1 : nextTier, s));
  const started = performance.now();

  const bubble = kind === "help"
    ? learnerBubble(E.helpBubble, true, E.lecturer)
    : learnerBubble(kind === "revised" ? revised : c.learner_input_ja, false,
        kind === "revised" ? E.lecturer : E.learner);
  $("eval-thread").append(bubble);
  try {
    let data;
    if (state.itemId === null) {
      data = await api.practiceStart({
        case_id: c.id, seed: cfg.seed, learner_level: cfg.learner_level, top_k: cfg.top_k,
        level_mode: cfg.level_mode, explain_lang: "ms",
        ...(kind === "revised" ? { attempt_ja: revised } : {}),
      });
    } else {
      data = await api.practiceTurn(state.itemId,
        kind === "help" ? { event: "help" } : { event: "attempt", attempt_ja: revised });
    }
    state.itemId = data.item_id;
    state.status = data.status;
    state.tier = data.tier;
    if (kind === "revised") $("revised").value = "";
    const turn = addTutorTurn(data, Math.round(performance.now() - started), undefined,
      kind === "help" ? "help" : "attempt",
      kind === "help" ? null : kind === "revised" ? revised : c.learner_input_ja);
    await loadRaw(turn);
    selectTurn(state.turns.length - 1);
    $("eval-status").textContent = ended() ? E.ended(state.status) : T.doneIn(timer.seconds());
    return true;
  } catch (err) {
    bubble.remove();
    showError($("eval-status"), err);
    return false;
  } finally {
    timer.stop();
  }
}

async function run(kind) {
  if (state.replay) {
    // Saved turns appear at once: "all" shows every remaining one.
    do replayStep(); while (kind === "all" && replayLeft());
    syncControls();
    return;
  }
  state.busy = true;
  syncControls();
  try {
    if (kind === "all") {
      // Tier 1 if needed, then "help" until the full correction (or a solved item).
      let ok = state.itemId === null ? await step("tier1") : true;
      while (ok && !ended()) ok = await step("help");
    } else {
      await step(kind);
    }
  } finally {
    state.busy = false;
    syncControls();
  }
}

function resetItem() {
  Object.assign(state, { itemId: null, status: "new", tier: 0, turns: [], selected: null, replayNext: 0 });
  $("eval-thread").replaceChildren();
  $("eval-status").textContent = "";
  $("eval-status").className = "";
  $("revised").value = "";
  renderInspector(null);
  syncControls();
}

function selectCase(id) {
  state.caseId = id;
  resetItem();
  showReplayCaseNote();
  renderCaseList();
  renderCaseDetail();
  syncControls();
}

// ---- Start ----

async function load() {
  try {
    [state.cases, state.config] = await Promise.all([api.getCases(), api.evalConfig()]);
    $("eval-settings").textContent = E.settings(state.config);
    renderCaseList();
  } catch (err) {
    showError($("eval-settings"), err);
  }
}

$("run-tier1").addEventListener("click", () => run("tier1"));
$("next-tier").addEventListener("click", () => run("help"));
$("run-all").addEventListener("click", () => run("all"));
$("reset").addEventListener("click", () => { resetItem(); showReplayCaseNote(); });
$("replay-select").addEventListener("change", (e) => setReplay(e.target.value));
$("send-revised").addEventListener("click", () => run("revised"));
$("print-case").addEventListener("click", printCase);
$("print-all").addEventListener("click", printAll);
$("revised").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && e.ctrlKey && !$("send-revised").disabled) run("revised");
});

renderInspector(null);
syncControls();
initPage();
load();
loadRuns();
