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
export const practiceStart = (body) => post("/api/practice/start", body);
export const practiceTurn = (itemId, body) =>
  post(`/api/practice/${encodeURIComponent(itemId)}/turn`, body);
export const annotate = (texts) => post("/api/annotate", { texts });
