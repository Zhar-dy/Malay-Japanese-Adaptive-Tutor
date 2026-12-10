import * as api from "./api.js";
import { T } from "./strings.js";

const $ = (id) => document.getElementById(id);

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

// ---- Status bar: four dots from /api/health ----

const HEALTH_EVERY_MS = 60_000;

function healthDots(h) {
  const ollamaModels = Object.entries(h.ollama.models || {});
  const missing = ollamaModels.filter(([, m]) => !m.installed).map(([name]) => name);
  return [
    {
      name: T.status.ollama,
      state: !h.ollama.reachable ? "bad" : missing.length ? "warn" : "ok",
      detail: !h.ollama.reachable ? T.status.down
        : missing.length ? T.status.missingModel(missing.join(", "))
        : `${T.status.ok} · ${h.llm_model}`,
    },
    {
      name: T.status.index,
      state: h.index.loaded ? "ok" : "bad",
      detail: h.index.loaded ? `${T.status.ok} · ${h.index.entries}` : T.status.indexMissing,
    },
    {
      // Optional until Phase 3: grey, not red.
      name: T.status.classifier,
      state: h.classifier.available ? "ok" : "off",
      detail: h.classifier.available ? T.status.ok : T.status.notInstalled,
    },
    {
      name: T.status.voicevox,
      state: h.voicevox.reachable ? "ok" : "off",
      detail: h.voicevox.reachable ? T.status.ok : T.status.down,
    },
  ];
}

function showHealth(dots, checkedAt) {
  const items = dots.map((d) => {
    const li = el("li", `dot dot-${d.state}`, d.name);
    li.title = `${d.name}: ${d.detail}\n${T.status.checkedAt(checkedAt)}`;
    return li;
  });
  $("health").replaceChildren(...items);
}

async function refreshHealth() {
  const checkedAt = new Date().toLocaleTimeString("ms-MY");
  try {
    showHealth(healthDots(await api.health()), checkedAt);
  } catch {
    const names = [T.status.ollama, T.status.index, T.status.classifier, T.status.voicevox];
    showHealth(names.map((name) => ({ name, state: "bad", detail: T.status.healthFailed })), checkedAt);
  }
}

// ---- Seconds counter shared by both modes ----

function startTimer(statusNode) {
  const started = Date.now();
  const seconds = () => Math.round((Date.now() - started) / 1000);
  statusNode.className = "";
  statusNode.textContent = T.generating(0);
  const id = setInterval(() => { statusNode.textContent = T.generating(seconds()); }, 500);
  return { seconds, stop: () => clearInterval(id) };
}

function showError(statusNode, err) {
  statusNode.className = "error";
  statusNode.textContent = T.error(err.status ?? 0, err.message);
  // A 503 usually means Ollama closed: update the dots now, not in a minute.
  if (err.status === 503 || err.status === 0) refreshHealth();
}

// ---- Ask mode ----

function sourceBox(s) {
  const box = el("details", "source");
  box.append(
    el("summary", null, `[${s.ref}] ${s.pattern ?? s.chunk_id} · ${s.jlpt_level} · ${T.score} ${s.score.toFixed(3)}`),
    el("pre", null, s.text),
  );
  if (s.source_url) {
    const link = el("a", null, T.sourceLink);
    link.href = s.source_url;
    link.target = "_blank";
    link.rel = "noopener";
    box.append(link);
  }
  return box;
}

function showAnswer(data) {
  $("answer").textContent = data.answer;
  $("answer").hidden = false;
  $("warnings").replaceChildren(...data.warnings.map((w) => el("li", "warning", w)));
  $("sources").replaceChildren(...data.sources.map(sourceBox));
}

async function ask() {
  const question = $("question").value.trim();
  $("status").className = "";
  if (!question) {
    $("status").textContent = T.ask.empty;
    return;
  }

  $("ask").disabled = true;
  $("answer").hidden = true;
  $("warnings").replaceChildren();
  $("sources").replaceChildren();
  const timer = startTimer($("status"));
  try {
    showAnswer(await api.ask({ question, level: $("level").value || null }));
    $("status").textContent = T.doneIn(timer.seconds());
  } catch (err) {
    showError($("status"), err);
  } finally {
    timer.stop();
    $("ask").disabled = false;
  }
}

// ---- Practice mode ----

// One item = one sentence the learner is working on. The backend owns the tier;
// the page only keeps the ids it needs for the next turn.
const practice = { sessionId: null, itemId: null, status: "new", busy: false };

function judgedLine(verdict) {
  const P = T.practice;
  if (verdict.judged_by === "not_judged") return P.notJudged;
  const parts = [P.judgedLine(verdict.attempt_is_correct ? P.correct : P.notYet,
                              P.judgedBy[verdict.judged_by] ?? verdict.judged_by)];
  if (verdict.judged_by === "case" && verdict.llm_said_correct) parts.push(P.llmSaidCorrect);
  if (!verdict.attempt_is_correct && verdict.error_focus && verdict.error_focus !== "none") {
    parts.push(P.focus(verdict.error_focus));
  }
  return parts.join(" · ");
}

function learnerBubble(text, isHelp) {
  const li = el("li", `bubble learner${isHelp ? " help" : ""}`);
  li.append(el("div", "who", T.practice.you), el("div", "text", text));
  if (!isHelp) li.lang = "ja";
  return li;
}

function tutorBubble(data) {
  const solved = data.status === "solved";
  const li = el("li", `bubble tutor tier-${solved ? "solved" : data.tier}`);
  const head = el("div", "who");
  head.append(el("span", "badge", solved ? T.practice.solved : data.tier_label ?? T.practice.tutor));
  if (!solved && data.bloom) head.append(el("small", "bloom", data.bloom));
  li.append(head, el("div", "text", data.message), el("small", "judged", judgedLine(data.verdict)));
  return li;
}

function addToThread(node) {
  $("thread").append(node);
  node.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

// Which controls can be used depends on the item status and on a request in flight.
function syncPracticeControls() {
  const ended = practice.status === "solved" || practice.status === "revealed";
  const started = practice.itemId !== null;
  $("meaning").readOnly = practice.busy || started;
  $("learner-level").disabled = practice.busy || started;
  $("explain-lang").disabled = practice.busy || started;
  $("attempt").disabled = practice.busy || ended;
  $("send").disabled = practice.busy || ended;
  $("help").disabled = practice.busy || ended || !started;
  $("new-item").disabled = practice.busy;
}

async function practiceRequest(event) {
  const P = T.practice;
  const status = $("practice-status");
  const meaning = $("meaning").value.trim();
  const attempt = $("attempt").value.trim();
  status.className = "";
  if (event === "attempt") {
    if (!meaning) { status.textContent = P.needMeaning; return; }
    if (!attempt) { status.textContent = P.needAttempt; return; }
  }

  practice.busy = true;
  syncPracticeControls();
  const bubble = learnerBubble(event === "help" ? P.helpBubble : attempt, event === "help");
  addToThread(bubble);
  const timer = startTimer(status);
  try {
    const data = practice.itemId === null
      ? await api.practiceStart({
          session_id: practice.sessionId,
          intended_meaning: meaning,
          attempt_ja: attempt,
          learner_level: $("learner-level").value,
          explain_lang: $("explain-lang").value,
        })
      : await api.practiceTurn(practice.itemId,
          event === "help" ? { event } : { event, attempt_ja: attempt });
    practice.sessionId = data.session_id;
    practice.itemId = data.item_id;
    practice.status = data.status;
    addToThread(tutorBubble(data));
    if (event === "attempt") $("attempt").value = "";
    status.textContent = T.doneIn(timer.seconds());
    if (data.status === "solved") status.textContent += ` · ${P.solvedEnd}`;
    if (data.status === "revealed") status.textContent += ` · ${P.revealed}`;
  } catch (err) {
    bubble.remove(); // the turn did not happen; keep the typed text so the learner can retry
    showError(status, err);
  } finally {
    timer.stop();
    practice.busy = false;
    syncPracticeControls();
    if (!$("attempt").disabled) $("attempt").focus();
  }
}

function newItem() {
  // Keep the session so all sentences of one sitting stay together in the log.
  Object.assign(practice, { itemId: null, status: "new" });
  $("thread").replaceChildren();
  $("meaning").value = "";
  $("attempt").value = "";
  $("practice-status").textContent = "";
  syncPracticeControls();
  $("meaning").focus();
}

// ---- Mode switch ----

function setMode(mode) {
  for (const button of document.querySelectorAll(".mode")) {
    button.setAttribute("aria-pressed", String(button.dataset.mode === mode));
  }
  $("practice-mode").hidden = mode !== "practice";
  $("ask-mode").hidden = mode !== "ask";
}

for (const button of document.querySelectorAll(".mode")) {
  button.addEventListener("click", () => setMode(button.dataset.mode));
}

$("send").addEventListener("click", () => practiceRequest("attempt"));
$("help").addEventListener("click", () => practiceRequest("help"));
$("new-item").addEventListener("click", newItem);
$("attempt").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && e.ctrlKey && !$("send").disabled) practiceRequest("attempt");
});

$("ask").addEventListener("click", ask);
$("question").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && e.ctrlKey) ask();
});

syncPracticeControls();
refreshHealth();
setInterval(refreshHealth, HEALTH_EVERY_MS);
