// What the user did on the open pages, the address, and the questions to the server.
import { $, IS_DEMO, esc, note } from "./parts.js";

export const API = `/api/${IS_DEMO ? "demo" : "real"}`;

/** A reload starts again, and the address keeps the place. */
export const ui = {
  form: { file: null, job: "", country: "", level: "entry" },
  start: null, cv: null, removed: new Set(), saved: null, source: "saved", limits: null, plan: "agent",
  report: null, percent: 0, compare: null, status: "", all: false, used: true, search: "", ad: null,
  roadmap: null, ticked: null, choosing: false, services: null, ai: null,
};

/** A page that only reads asks a second time when an answer gets lost. What starts something (POST) is sent only once. */
const ask = (path, options) => fetch(path, options).catch(async (problem) => {
  if (options.method) throw problem;
  await new Promise((done) => setTimeout(done, 300));
  return fetch(path, options);
});

export async function api(path, body) {
  const options = { headers: {} };
  if (body !== undefined) {
    options.method = "POST";
    options.headers["X-Uptick"] = "1";
    if (body instanceof FormData) options.body = body;
    else {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
  }
  let response;
  try {
    response = await ask(path, options);
  } catch {
    throw Object.assign(new Error("Uptick does not answer. Is the window where you started it still open?"), { isOff: true });
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "Something went wrong.");
  return data;
}

/** The address: #ads/12?match=strong */
export function place() {
  const [path, query] = location.hash.slice(1).split("?"), [page, id] = path.split("/");
  return { page: page || "home", id: id || "", match: new URLSearchParams(query).get("match") || "" };
}
export const ofReport = (path = "") => `${API}/reports/${place().id}${path}`;

// The home page shows the report that was opened last.
const LAST = `report-${API}`;
export const lastReport = () => sessionStorage.getItem(LAST) || "";
export const rememberReport = (id) => sessionStorage.setItem(LAST, id);
export const forgetReport = () => sessionStorage.removeItem(LAST);

export function fail(problem, box = $("#alert")) {
  box.innerHTML = note(esc(problem.message), "", "alert");
  box.scrollIntoView({ block: "nearest" });
}
