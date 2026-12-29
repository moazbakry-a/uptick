// The pages around a report: New report, CV check, progress, Reports and AI model.
import { IS_DEMO, disc, esc, icon, note } from "./parts.js";
import { ui } from "./state.js";
import { reportLine } from "./home.js";

/** Every page has a ring on the left, and on the right its title and the most important things. */
export const top = ({ ring, under = "", kicker = "", tools = "", title, content = "", look = "" }) => `
  <div class="top ${look}">
    <div class="dial">${ring}${under}</div>
    <div class="words">
      ${kicker ? `<div class="between kicker"><p class="caps mut" data-in>${kicker}</p>${tools ? `<div class="tools" data-in>${tools}</div>` : ""}</div>` : ""}
      <h1 class="serif" tabindex="-1" data-in>${title}</h1>
      <div class="rule" data-in></div>
      <div id="alert"></div>
      ${content}
    </div>
  </div>`;

/** flight.js draws the ring at this place. `share` is the bright part, from 0 to 1. */
export const ring = (symbol, value = "", share = 1, name = "") =>
  `<div class="slot" data-share="${share}" ${name ? `role="img" aria-label="${name}: ${esc(value)}"` : ""}>${icon(symbol)}${value ? `<b class="value serif ${value.length > 4 ? "long" : ""}">${esc(value)}</b>` : ""}</div>`;

const step = (number) => `Step ${number} of 3`;
const small = (text) => `<p class="mut under" data-in>${text}</p>`;
export const fold = (title, content, id = "") => `<details class="fold" ${id ? `id="${id}"` : ""} data-in><summary class="caps">${title}</summary><div>${content}</div></details>`;

export const problemPage = (problem) => top({
  ring: ring("warn", "", 0), title: "Sorry", content: `${note(esc(problem.message), "", "alert")}<p data-in>${problem.isOff
    ? '<button class="btn go" data-act="open">Try again</button>' : '<a class="btn go" href="#new">New report</a>'}</p>`,
});
export const noReportPage = () => top({
  ring: ring("plus", "", 0), title: "No report yet", content: '<p data-in><a class="btn go" href="#new">New report</a></p>',
});

// ---- New report ----
export function newPage() {
  const s = ui.start, f = ui.form;
  if (!s.is_ready) return missingPage(s);
  const cv = IS_DEMO ? s.cv : f.file?.name;
  const inside = `<span class="inside">${icon(cv ? "done" : "upload")}<b>${cv ? esc(cv) : "Drop your CV"}</b><small>${IS_DEMO ? "Mariam Samir, an invented person" : cv ? "Change" : "PDF or Word, in English"}</small></span>`;
  const slot = IS_DEMO
    ? `<div class="slot" data-share="1">${icon("check")}${inside}</div>`
    : `<label class="slot drop" id="drop" data-share="${cv ? 1 : 0}">${icon("check")}${inside}<input type="file" id="file" class="sr" accept=".pdf,.docx" aria-label="Your CV"></label>`;
  const countries = Object.entries(s.countries).map(([code, name]) => `<option value="${code}" ${code === f.country ? "selected" : ""}>${esc(name)}</option>`);
  return top({
    ring: slot, kicker: step(1), title: "New report",
    content: `<form class="stack" id="form" novalidate>
      <div class="two" data-in>
        <label class="field"><span>Job</span><input type="text" id="job" value="${esc(f.job)}" placeholder="QA Engineer" maxlength="100" ${IS_DEMO ? "readonly" : ""}></label>
        <label class="field"><span>Country</span><select id="country">${f.country ? "" : '<option value="">Choose</option>'}${countries.join("")}</select></label>
      </div>
      <div class="field" data-in><span id="level">Level in this job</span><div class="seg" role="group" aria-labelledby="level">${s.levels.map((l) => `<button type="button" data-level="${l.id}" aria-pressed="${f.level === l.id}">${l.name}<small>${l.years}</small></button>`).join("")}</div></div>
      <div class="send" data-in><button class="btn go" id="check">Check my CV</button>${IS_DEMO ? "" : `<p class="mut">Your CV text goes to ${esc(s.ai)}, without your contact details. ${esc(s.privacy)}.</p>`}</div>
    </form>`,
  });
}
function missingPage(s) {
  const need = (name, text, button) => `<li class="between" data-in><span>${name}<small>${esc(text || "Ready")}</small></span>${text ? button : icon("done")}</li>`;
  return top({
    ring: ring("model", "", 0), title: s.needs_ai && s.needs_ads_key ? "Two things are missing" : "One thing is missing",
    content: `<ul class="needs">${need("AI model", s.needs_ai, '<a class="btn go" href="#model">Choose</a>')}${need("Job ads", s.needs_ads_key && "Write a JSearch or TheirStack key into the file .env", "")}</ul>
      <p class="under" data-in><a class="btn" href="/?demo=1">Try the demo</a></p>`,
  });
}

// ---- CV check ----
export function cvPage() {
  const { cv } = ui;
  if (!cv) return top({ ring: ring("check", "", 0), title: "CV check", content: '<p data-in>Please add your CV again.</p><p class="under" data-in><a class="btn go" href="#new">New report</a></p>' });
  const fix = cv.checks.filter((c) => !c.passed), passed = cv.checks.filter((c) => c.passed);
  const checks = (list, symbol) => list.map((c) => `<li>${icon(symbol)}<span>${esc(c.name)}<small>${esc(c.note)}</small></span></li>`).join("");
  return `${top({
    ring: ring("done", fix.length ? String(fix.length) : "", passed.length / cv.checks.length), under: small(fix.length ? "to fix" : "All checks passed"),
    kicker: `${step(2)} · ${esc(cv.job)} · ${esc(cv.country)} · ${cv.level}`, title: "CV check",
    tools: '<a class="btn small" href="#new">Change</a>',
    content: `${cv.hint ? `<div class="note calm" role="note" data-in>${icon("info")}<span>${esc(cv.hint)}</span></div>` : ""}
      ${fix.length ? `<ul class="checks" id="fix" data-in>${checks(fix, "warn")}</ul>` : ""}
      ${fold(`${passed.length} passed`, `<ul class="checks good">${checks(passed, "done")}</ul>`)}`,
  })}
  <div class="pair even">
    <section class="frame" data-in><h2 class="caps">Job titles to search</h2><p class="mut">${esc(cv.meaning)}</p><div class="chips" id="titles">${titles()}</div></section>
    <section class="frame" id="cost" data-in>${cost()}</section>
  </div>
  <div class="make" data-in><button class="btn go large" data-act="make">Make the report</button></div>
  ${fold(`What ${esc(ui.start?.ai || "the AI")} gets`, `<p class="mut">Without your contact details</p><pre id="ai-text">${esc(cv.ai_text)}</pre>`)}
  ${fold("What a system reads in your CV", `<pre id="whole-text">${esc(cv.whole_text)}</pre>`)}`;
}
export function titles() {
  const { titles: names, related } = ui.cv;
  const chip = (title, more) => {
    const isOff = ui.removed.has(title);
    return `<span class="chip ${isOff ? "off" : ""}"><bdi>${esc(title)}</bdi>${more}<button class="icon-btn" data-title="${esc(title)}" aria-label="${isOff ? "Add" : "Remove"} ${esc(title)}">${icon(isOff ? "plus" : "close")}</button></span>`;
  };
  return `<span class="chip main">${esc(names[0])}</span>${names.slice(1).map((t) => chip(t, "")).join("")}${related.map((t) => chip(t, "<small>related</small>")).join("")}`;
}
export function cost() {
  const { cv, saved, limits } = ui, isSearch = !saved || ui.source === "search";
  const field = (id, name, most) => `<label class="field"><span>${name}</span><input type="number" min="0" max="${most}" step="1" data-limit="${id}" value="${limits[id]}"></label>`;
  const source = (id, name, text) => `<button type="button" data-source="${id}" aria-pressed="${isSearch === (id === "search")}">${name}<small>${text}</small></button>`;
  const left = cv.credits_left === null ? "" : ` · ${cv.credits_left} left`;
  return `<h2 class="caps">${saved ? "Job ads" : "Highest cost"}</h2>
    ${saved ? `<div class="seg" role="group" aria-label="Job ads">${source("saved", `Use ${saved.count} saved ads`, `Free · ${saved.date}`)}${source("search", "Search again", "Adds new ads")}</div>` : ""}
    ${isSearch ? `<div class="two">
      ${cv.sources.includes("TheirStack") ? field("max_credits", `TheirStack credits${left}`, mostCredits()) : ""}
      ${cv.sources.includes("JSearch") ? field("max_requests", "JSearch requests · 200 free a month", 40) : ""}
      <label class="field"><span>Search plan</span><select id="plan"><option value="agent" ${ui.plan === "agent" ? "selected" : ""}>AI agent, with insights</option><option value="fixed" ${ui.plan === "fixed" ? "selected" : ""}>Fixed steps, no insights</option></select></label></div>
      ${cv.credits_problem ? `<p class="mut">The app could not read how many credits are left. ${esc(cv.credits_problem)}</p>` : ""}` : ""}`;
}
export const mostCredits = () => Math.min(320, ui.cv.credits_left ?? 320);

// ---- A report that is not ready ----
const PHASES = [["check", "Check"], ["collect", "Collect"], ["analyze", "Analyze"], ["match", "Match"]];

export function waitingPage() {
  const p = ui.report, problem = p.was_stopped ? "" : p.error; // to stop a report is not a problem
  return `${top({
    ring: ring("collect", "", 0), kicker: `${step(3)} · ${esc(p.job)} · ${esc(p.market)} · ${p.level}`,
    title: p.is_running ? "Making your report" : "This report is not ready",
    content: `${problem ? note(esc(problem), "", "alert") : ""}
      <div class="sr" role="progressbar" aria-label="Progress" aria-valuemin="0" aria-valuemax="100"></div>
      <ol class="phases">${PHASES.map(([symbol, name]) => `<li data-in>${disc(symbol)}<span>${name}<small></small></span></li>`).join("")}</ol>
      <div class="send" data-in>${p.is_running ? '<button class="btn" data-act="stop" id="stop">Stop</button><p class="mut">This can take some minutes. You can close this page.</p>'
        : `<button class="btn go" data-act="continue" ${p.other_is_running ? "disabled" : ""}>Continue</button><p class="mut">${p.other_is_running ? "Another report is being made. This one can continue after it." : problem ? "" : "Everything until here is saved."}</p>`}</div>`,
  })}${fold("Steps", '<ol class="numbered" id="log"></ol>')}`;
}
/** What each of the four steps says now, and how far the report is. */
export function progress() {
  const p = ui.report, now = PHASES.findIndex(([symbol]) => symbol === p.phase);
  ui.percent = Math.max(ui.percent, p.percent); // it never goes back
  const read = now < 3 && p.read < p.found ? `${p.read} of ${p.found} ads read` : `${p.read} ads read`;
  const texts = ["Your CV is ready", p.found || now === 1 ? `${p.found} ads found` : "", p.read || now === 2 ? read : "", now === 3 ? `${p.approved} ads approved` : ""];
  return { now, texts, percent: ui.percent, symbol: p.phase };
}

// ---- Reports ----
export const reportsPage = () => {
  const { reports } = ui.start;
  return reports.length ? top({
    ring: ring("reports", String(reports.length)), title: "Reports",
    content: `<ul class="list wide-lines">${reports.map((one) => reportLine(one).replace("<li>", "<li data-in>")).join("")}</ul>
      <p class="under" data-in><a class="btn go" href="#new">New report</a></p>`,
  }) : noReportPage();
};

// ---- AI model ----
export function modelPage() {
  const { services, chosen, test_calls: calls } = ui.services, a = ui.ai, s = services.find((x) => x.id === a.service), isOther = s.id === "other";
  const inUse = services.find((x) => x.id === chosen);
  const field = (part, name, more) => `<label class="field"><span>${name}</span><input data-ai="${part}" value="${esc(a[part])}" spellcheck="false" autocomplete="off" ${more}></label>`;
  const key = s.has_key ? "Saved. Paste a new key to change it" : isOther ? "Not needed on your own computer" : "Paste your key";
  return top({
    ring: ring("model", inUse.name), under: small(inUse.has_key || chosen === "other" ? "In use" : "Needs a key"),
    kicker: IS_DEMO ? "The demo works without a model" : "", title: "AI model",
    content: `<fieldset class="services" aria-label="Service" data-in>${services.map((x) => `<label><input type="radio" name="service" value="${x.id}" ${x.id === s.id ? "checked" : ""}><b>${esc(x.name)}</b><small>${x.id === chosen ? "In use" : esc(x.price)}</small></label>`).join("")}</fieldset>
      <div class="stack under">
        ${isOther ? `<div data-in>${field("address", "Address", 'type="text" placeholder="https://api.example.com/v1" maxlength="500"')}</div>` : ""}
        <div data-in>${field("key", "API key", `type="password" placeholder="${key}" maxlength="500"`)}</div>
        <div class="two" data-in>${field("reader_model", "Reads the ads", 'type="text" list="models" placeholder="Model name" maxlength="100"')}${field("agent_model", "Plans the search", 'type="text" list="models" placeholder="Model name" maxlength="100"')}</div>
        <datalist id="models">${s.suggestions.map((m) => `<option value="${esc(m)}">`).join("")}</datalist>
        <dl class="facts" data-in><dt>Price</dt><dd>${esc(s.price)}</dd><dt>Your CV text</dt><dd>${esc(s.privacy)}</dd>${s.keys_at ? `<dt>Get a key</dt><dd><a href="${esc(s.keys_at)}" target="_blank" rel="noopener noreferrer">${esc(new URL(s.keys_at).host)}</a></dd>` : ""}</dl>
        <div class="send" data-in><button class="btn" data-act="test">Test</button><button class="btn go" data-act="save">Save</button><p class="mut" id="result" role="status">The test uses ${calls} calls</p></div>
      </div>`,
  });
}
