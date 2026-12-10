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

$("ask").addEventListener("click", ask);
$("question").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && e.ctrlKey) ask();
});

refreshHealth();
setInterval(refreshHealth, HEALTH_EVERY_MS);
