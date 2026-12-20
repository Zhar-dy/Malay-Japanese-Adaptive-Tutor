import * as api from "./api.js";
import { T } from "./strings.js";
import {
  $, el, initPage, learnerBubble, renderTutorText, showError, sourceOpener, startTimer, tutorBubble,
} from "./common.js";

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
  $("answer").replaceChildren(renderTutorText(data.answer, data.sources, sourceOpener(data.sources)));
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
// level: grammar sources up to this level. Starts at N5 (the prototype targets N5 learners) and
// changes only when the learner accepts a suggestion.
const practice = { sessionId: null, itemId: null, status: "new", busy: false, level: "N5" };
// Hiragana, katakana or kanji (same range as the backend's precheck.has_japanese).
const JAPANESE = /[\u3041-\u3096\u30a1-\u30fa\u30fc\uff66-\uff9d\u3400-\u4dbf\u4e00-\u9fff々]/;

function addToThread(node) {
  $("thread").append(node);
  node.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

function showLevel(level) {
  practice.level = level;
  $("practice-level").textContent = T.practice.level(level);
}

// Shown when a sentence ends with 2 good (or 2 revealed) results in a row. Nothing changes
// unless the learner accepts.
function suggestionCard(suggestion) {
  const P = T.practice;
  const current = practice.level;
  const card = el("li", "bubble suggestion");
  const text = el("div", "text", suggestion.direction === "up"
    ? P.suggestUp(suggestion.streak, suggestion.level)
    : P.suggestDown(suggestion.streak, suggestion.level));
  const yes = el("button", "primary", P.acceptLevel(suggestion.level));
  const no = el("button", null, P.keepLevel(current));
  const buttons = el("div", "row");
  buttons.append(yes, no);
  card.append(text, buttons);

  const done = (message) => card.replaceChildren(el("div", "text", message));
  yes.addEventListener("click", async () => {
    yes.disabled = no.disabled = true;
    try {
      const progress = await api.practiceLevel(practice.sessionId, suggestion.level);
      showLevel(progress.learner_level);
      done(P.levelChanged(progress.learner_level));
    } catch (err) {
      yes.disabled = no.disabled = false;
      showError($("practice-status"), err);
    }
  });
  no.addEventListener("click", () => done(P.levelKept(current)));
  return card;
}

// Which controls can be used depends on the item status and on a request in flight.
function syncPracticeControls() {
  const ended = practice.status === "solved" || practice.status === "revealed";
  const started = practice.itemId !== null;
  $("meaning").readOnly = practice.busy || started;
  $("explain-lang").disabled = practice.busy || started;
  $("attempt").disabled = practice.busy || ended;
  $("send").disabled = practice.busy || ended;
  $("help").disabled = practice.busy || ended || !started;
  $("new-item").disabled = practice.busy;
}

async function startItem(meaning, attempt) {
  const body = {
    session_id: practice.sessionId,
    intended_meaning: meaning,
    attempt_ja: attempt,
    learner_level: practice.level,
    explain_lang: $("explain-lang").value,
  };
  try {
    return await api.practiceStart(body);
  } catch (err) {
    // The saved session is gone (e.g. the log database was reset): start a new one.
    if (err.status !== 404 || body.session_id === null) throw err;
    return api.practiceStart({ ...body, session_id: null });
  }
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
    if (!JAPANESE.test(attempt)) { status.textContent = P.needJapanese; return; }
  }

  practice.busy = true;
  syncPracticeControls();
  const bubble = learnerBubble(event === "help" ? P.helpBubble : attempt, event === "help");
  addToThread(bubble);
  const timer = startTimer(status);
  try {
    const data = practice.itemId === null
      ? await startItem(meaning, attempt)
      : await api.practiceTurn(practice.itemId,
          event === "help" ? { event } : { event, attempt_ja: attempt });
    practice.sessionId = data.session_id;
    practice.itemId = data.item_id;
    practice.status = data.status;
    const brief = data.tier === 1 && data.retrieval?.brief_hint;
    addToThread(tutorBubble(data, brief ? P.briefHint : undefined));
    if (data.progress) showLevel(data.progress.learner_level);
    const ended = data.status === "solved" || data.status === "revealed";
    if (ended && data.progress?.suggestion) addToThread(suggestionCard(data.progress.suggestion));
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
initPage();
