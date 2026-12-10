const $ = (id) => document.getElementById(id);

function show(data) {
  $("answer").textContent = data.answer;
  $("answer").hidden = false;

  for (const warning of data.warnings) {
    const li = document.createElement("li");
    li.className = "warning";
    li.textContent = warning;
    $("warnings").append(li);
  }

  for (const s of data.sources) {
    const box = document.createElement("details");
    box.className = "source";
    const summary = document.createElement("summary");
    summary.textContent = `[${s.ref}] ${s.pattern ?? s.chunk_id} · ${s.jlpt_level} · skor ${s.score.toFixed(3)}`;
    const text = document.createElement("pre");
    text.textContent = s.text;
    box.append(summary, text);
    if (s.source_url) {
      const link = document.createElement("a");
      link.href = s.source_url;
      link.textContent = "Sumber asal";
      link.target = "_blank";
      link.rel = "noopener";
      box.append(link);
    }
    $("sources").append(box);
  }
}

async function ask() {
  const question = $("question").value.trim();
  $("status").className = "";
  if (!question) {
    $("status").textContent = "Tulis soalan dahulu.";
    return;
  }

  $("ask").disabled = true;
  $("answer").hidden = true;
  $("warnings").replaceChildren();
  $("sources").replaceChildren();
  const started = Date.now();
  const seconds = () => Math.round((Date.now() - started) / 1000);
  const timer = setInterval(() => {
    $("status").textContent = `Menjana… ${seconds()} s`;
  }, 500);

  try {
    const response = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, level: $("level").value || null }),
    });
    const data = await response.json();
    if (!response.ok) {
      const detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      throw new Error(`${response.status}: ${detail}`);
    }
    show(data);
    $("status").textContent = `Siap dalam ${seconds()} s`;
  } catch (err) {
    $("status").className = "error";
    $("status").textContent = `Ralat ${err.message}`;
  } finally {
    clearInterval(timer);
    $("ask").disabled = false;
  }
}

$("ask").addEventListener("click", ask);
$("question").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && e.ctrlKey) ask();
});
