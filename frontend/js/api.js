// Every call to the backend lives here. A non-OK reply becomes an ApiError that
// carries the HTTP status and the server's own message.

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

// FastAPI sends `detail` as a string, or as a list of field errors for a 422.
function detailText(detail) {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((d) => `${(d.loc || []).slice(1).join(".") || "body"}: ${d.msg}`).join("; ");
  }
  return JSON.stringify(detail);
}

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(path, options);
  } catch (err) {
    throw new ApiError(0, err.message); // server not running or network down
  }
  let data = null;
  try {
    data = await response.json();
  } catch {
    // a non-JSON reply (e.g. a proxy error page) is handled below
  }
  if (!response.ok) {
    const message = data && "detail" in data ? detailText(data.detail) : response.statusText;
    throw new ApiError(response.status, message);
  }
  return data;
}

function post(path, body) {
  return request(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export const health = () => request("/api/health");
export const ask = (body) => post("/api/ask", body);
export const getCases = () => request("/api/eval/cases");
export const evalConfig = () => request("/api/eval/config");
export const evalRuns = () => request("/api/eval/runs");
export const evalRun = (runId) => request(`/api/eval/runs/${encodeURIComponent(runId)}`);
// Evidence export (plain links: the browser downloads the file).
export const exportCsvUrl = (runId) =>
  `/api/export/eval.csv${runId ? `?run_id=${encodeURIComponent(runId)}` : ""}`;
export const exportItemUrl = (itemId) => `/api/export/items/${encodeURIComponent(itemId)}.json`;
export const practiceItem = (itemId) => request(`/api/practice/${encodeURIComponent(itemId)}`);
export const practiceStart = (body) => post("/api/practice/start", body);
export const practiceTurn = (itemId, body) =>
  post(`/api/practice/${encodeURIComponent(itemId)}/turn`, body);
export const practiceLevel = (sessionId, level) =>
  post(`/api/practice/session/${encodeURIComponent(sessionId)}/level`, { learner_level: level });
export const annotate = (texts) => post("/api/annotate", { texts });
export const ttsSpeakers = () => request("/api/tts/speakers");

// Audio comes back as a WAV blob, not JSON, so it has its own small fetch.
export async function tts(text) {
  let response;
  try {
    response = await fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
  } catch (err) {
    throw new ApiError(0, err.message);
  }
  if (!response.ok) {
    let message = response.statusText;
    try {
      const data = await response.json();
      if ("detail" in data) message = detailText(data.detail);
    } catch {
      // keep the status text
    }
    throw new ApiError(response.status, message);
  }
  return { blob: await response.blob(), cache: response.headers.get("X-TTS-Cache") };
}
