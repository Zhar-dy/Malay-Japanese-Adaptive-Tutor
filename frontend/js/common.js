// Parts shared by the practice page (index.html) and the lecturer page (evaluate.html):
// tutor text with [S1] chips, chat bubbles, the sentence card, the source drawer,
// the status dots and the seconds counter.
import * as api from "./api.js";
import { japaneseRun, playButton, showCredit } from "./audio.js";
import { T } from "./strings.js";

export const $ = (id) => document.getElementById(id);

export function el(tag, className, text) {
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

export function chip(ref, onChip) {
  const button = el("button", "chip", ref);
  button.type = "button";
  button.addEventListener("click", () => onChip(ref));
  return button;
}

// Japanese text in a reply (2+ kana/kanji, may include 、。！？・ inside): click to hear it.
const JA_RUN = /[぀-ヿ㐀-䶿一-鿿々][぀-ヿ㐀-䶿一-鿿々、。！？・]*/g;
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

export function renderTutorText(text, sources, onChip) {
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

export const sourceOpener = (sources) => (ref) => {
  const source = sources.find((s) => s.ref === ref);
  if (source) openSource(source);
};

export function sourceChips(sources) {
  const row = el("div", "source-row");
  row.append(el("small", null, T.sources), ...sources.map((s) => {
    const button = chip(s.ref, sourceOpener(sources));
    button.title = `${s.pattern ?? s.chunk_id} · ${s.jlpt_level}`;
    return button;
  }));
  return row;
}

// ---- Chat bubbles ----

export function judgedLine(verdict) {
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

export function guardLine(guard) {
  if (!guard.leak_checked) return null;
  if (guard.replaced) return T.guard.replaced;
  if (guard.regenerated) return T.guard.regenerated;
  return T.guard.passed;
}

export function learnerBubble(text, isHelp, who = T.practice.you) {
  const li = el("li", `bubble learner${isHelp ? " help" : ""}`);
  li.append(el("div", "who", who), el("div", "text", text));
  if (!isHelp) li.lang = "ja";
  return li;
}

export function sentenceCard(sentence) {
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

// extra: optional text shown at the right of the badge line (e.g. "12.4 s" on the lecturer page).
export function tutorBubble(data, extra) {
  const solved = data.status === "solved";
  const li = el("li", `bubble tutor tier-${solved ? "solved" : data.tier}`);
  const head = el("div", "who");
  head.append(el("span", "badge", solved ? T.practice.solved : data.tier_label ?? T.practice.tutor));
  if (!solved && data.bloom) head.append(el("small", "bloom", data.bloom));
  if (extra) head.append(el("small", "extra", extra));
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

// ---- Status bar: four dots from /api/health ----

const HEALTH_EVERY_MS = 60_000;
export let lastHealth = null; // the latest /api/health reply (the lecturer page shows model digests)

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
      // Optional parts are grey, not red, when missing.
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

export async function refreshHealth() {
  const checkedAt = new Date().toLocaleTimeString("ms-MY");
  try {
    lastHealth = await api.health();
    showHealth(healthDots(lastHealth), checkedAt);
  } catch {
    const names = [T.status.ollama, T.status.index, T.status.classifier, T.status.voicevox];
    showHealth(names.map((name) => ({ name, state: "bad", detail: T.status.healthFailed })), checkedAt);
  }
}

// ---- Seconds counter and errors ----

export function startTimer(statusNode, label = T.generating) {
  const started = Date.now();
  const seconds = () => Math.round((Date.now() - started) / 1000);
  statusNode.className = "";
  statusNode.textContent = label(0);
  const id = setInterval(() => { statusNode.textContent = label(seconds()); }, 500);
  return { seconds, stop: () => clearInterval(id) };
}

export function showError(statusNode, err) {
  statusNode.className = "error";
  statusNode.textContent = T.error(err.status ?? 0, err.message);
  // A 503 usually means Ollama closed: update the dots now, not in a minute.
  if (err.status === 503 || err.status === 0) refreshHealth();
}

// ---- Page start: drawer keys, status dots, VOICEVOX credit ----

export function initPage() {
  $("drawer-close").addEventListener("click", closeSource);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !$("drawer").hidden) closeSource();
  });
  refreshHealth();
  showCredit();
  setInterval(refreshHealth, HEALTH_EVERY_MS);
}
