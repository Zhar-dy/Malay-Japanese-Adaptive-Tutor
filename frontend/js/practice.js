import * as api from "./api.js";
import { japaneseRun, playButton, showCredit } from "./audio.js";
import { T } from "./strings.js";

const $ = (id) => document.getElementById(id);

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

// ---- Tutor text: [S1] chips and **bold**, built from DOM nodes only ----
// Model output is never parsed as HTML, so "<b>x</b>" in a reply stays plain text.

// [S1], [S1, S2]; a bare S1 also becomes a chip when that source exists
// (the model sometimes drops the brackets).
const CITE = /\[(S\d+(?:\s*,\s*S\d+)*)\]|\bS(\d+)\b/g;

function chip(ref, onChip) {
  const button = el("button", "chip", ref);
  button.type = "button";
  button.addEventListener("click", () => onChip(ref));
  return button;
}

// Japanese text in a reply (2+ kana/kanji, may include 、。！？・ inside): click to hear it.
const JA_RUN = /[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff々][\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff々、。！？・]*/g;
const JA_PUNCT = /[、。！？・]/g;

function appendWithJapanese(target, text) {
  let last = 0;
  for (const m of text.matchAll(JA_RUN)) {
    if (m[0].replace(JA_PUNCT, "").length < 2) continue; // a lone particle like を stays text
    target.append(text.slice(last, m.index), japaneseRun(m[0]));
    last = m.index + m[0].length;
  }
  target.append(text.slice(last));
}

function appendWithChips(target, text, known, onChip) {
  let last = 0;
  for (const m of text.matchAll(CITE)) {
    const refs = m[1] ? m[1].split(/\s*,\s*/) : [`S${m[2]}`];
    if (!refs.every((ref) => known.has(ref))) continue; // unknown ref: leave as text
    appendWithJapanese(target, text.slice(last, m.index));
    target.append(...refs.map((ref) => chip(ref, onChip)));
    last = m.index + m[0].length;
  }
  appendWithJapanese(target, text.slice(last));
}

function renderTutorText(text, sources, onChip) {
  const known = new Set(sources.map((s) => s.ref));
  const fragment = document.createDocumentFragment();
  // Odd pieces sit between ** pairs. An unpaired ** is dropped, never shown.
  const pieces = text.split("**");
  if (pieces.length % 2 === 0) pieces.splice(-2, 2, pieces.at(-2) + pieces.at(-1));
  pieces.forEach((piece, i) => {
    if (i % 2 === 0) {
      appendWithChips(fragment, piece, known, onChip);
    } else {
      const strong = el("strong");
      appendWithChips(strong, piece, known, onChip);
      fragment.append(strong);
    }
  });
  return fragment;
}

// ---- Source drawer ----

function openSource(source) {
  $("drawer-title").textContent = `[${source.ref}] ${source.pattern ?? source.chunk_id}`;
  $("drawer-meta").textContent = `${source.jlpt_level} · ${T.score} ${source.score.toFixed(3)}`;
  $("drawer-text").textContent = source.text;
  $("drawer-link").hidden = !source.source_url;
  if (source.source_url) $("drawer-link").href = source.source_url;
  $("drawer").hidden = false;
  $("drawer-close").focus();
}

function closeSource() {
  $("drawer").hidden = true;
}

const sourceOpener = (sources) => (ref) => {
  const source = sources.find((s) => s.ref === ref);
  if (source) openSource(source);
};

function sourceChips(sources) {
  const row = el("div", "source-row");
  row.append(el("small", null, T.sources), ...sources.map((s) => {
    const button = chip(s.ref, sourceOpener(sources));
    button.title = `${s.pattern ?? s.chunk_id} · ${s.jlpt_level}`;
    return button;
  }));
  return row;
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
const practice = { sessionId: null, itemId: null, status: "new", busy: false };
// The prototype targets N5 learners: grammar sources are N5 only.
const LEARNER_LEVEL = "N5";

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
  const text = el("div", "text");
  text.append(renderTutorText(data.message, data.sources, sourceOpener(data.sources)));
  li.append(head, text);
  if (data.sentence) li.append(sentenceCard(data.sentence));
  if (data.sources.length) li.append(sourceChips(data.sources));
  li.append(el("small", "judged", judgedLine(data.verdict)));
  const notes = [...data.warnings, ...(data.truncated ? [T.truncated] : [])];
  if (notes.length) {
    const list = el("ul", "notes");
    list.append(...notes.map((note) => el("li", "warning", note)));
    li.append(list);
  }
  const guard = guardLine(data.guard);
  if (guard) li.append(el("small", "guard", guard));
  return li;
}

function sentenceCard(sentence) {
  const card = el("div", "sentence-card");
  const ja = el("p", "ja");
  const jaText = el("span", null, sentence.ja);
  jaText.lang = "ja";
  ja.append(jaText, " ", playButton(sentence.ja));
  card.append(el("div", "card-title", T.card.title), ja);
  if (sentence.romaji) {
    const romaji = el("p", "romaji", sentence.romaji);
    romaji.append(" ", el("small", null, `(${T.card.romaji})`));
    card.append(romaji);
  }
  if (sentence.ms) card.append(el("p", "ms", `${T.card.meaning}: ${sentence.ms}`));
  return card;
}

function guardLine(guard) {
  if (!guard.leak_checked) return null;
  if (guard.replaced) return T.guard.replaced;
  if (guard.regenerated) return T.guard.regenerated;
  return T.guard.passed;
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
    learner_level: LEARNER_LEVEL,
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

$("drawer-close").addEventListener("click", closeSource);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !$("drawer").hidden) closeSource();
});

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
showCredit();
setInterval(refreshHealth, HEALTH_EVERY_MS);
