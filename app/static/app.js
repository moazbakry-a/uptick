// The start of the app: it opens the page of the address and answers all clicks.
import { $, $$, CIRCLES, IS_DEMO, esc, footer, icon, note, toast } from "./parts.js";
import { API, api, fail, forgetReport, lastReport, ofReport, place, rememberReport, ui } from "./state.js";
import { still } from "./light.js";
import * as flight from "./flight.js";
import * as sky from "./sky.js";
import { homePage } from "./home.js";
import { cost, cvPage, modelPage, mostCredits, newPage, noReportPage, problemPage, progress, reportsPage, titles, waitingPage } from "./pages.js";
import { adDetail, adList, choice, comparing, menu, openInfo, openInsight, openPanel, openSkill, reportPage, skillList } from "./report.js";

const REPORT_PAGES = CIRCLES.map(([page]) => page);
const OTHER_PAGES = { new: newPage, cv: cvPage, reports: reportsPage, model: modelPage };
const isReportPage = (page) => REPORT_PAGES.includes(page);
const view = $("#view"); // for a moment, the last page still stands beside it
const narrow = matchMedia("(max-width: 1080px)"); // here, an ad opens in the panel

// ---- Opening a page ----
let visits = 0, timer, shown = "", homeText = "", clicked = null;

const go = (address) => { if (location.hash === address) open(); else location.hash = address; };

/** Gets what the page needs. */
async function load({ page, id }) {
  if (!ui.start || ["home", "new", "reports"].includes(page)) {
    ui.start = await api(`${API}/start`);
    if (IS_DEMO) {
      ui.form.job = ui.start.job;
      ui.form.country ||= Object.keys(ui.start.countries)[0];
    }
  }
  if (page === "model") {
    ui.services = await api("/api/ai");
    ui.ai ??= newChoice(ui.services.chosen);
  }
  if (isReportPage(page) && id) await loadReport(id, page === "report");
}
async function loadReport(id, isFresh) {
  const isOther = ui.report?.id !== +id || !ui.report.is_done;
  if (isOther) Object.assign(ui, { percent: 0, ad: null, compare: null, roadmap: null });
  if (isOther || isFresh) ui.report = await api(`${API}/reports/${encodeURIComponent(id)}`); // fresh: other reports to compare
  rememberReport(id);
  if (!ui.report.is_done || ui.roadmap) return;
  setRoadmap(await api(`${API}/reports/${id}/roadmap`));
}
/** The ticks: the skills that the user chose last, or else the suggestion. */
function setRoadmap(map) {
  const chosen = map.roadmap?.items.filter((x) => !x.is_extra).map((x) => x.skill);
  const ticked = map.groups.flatMap((g) => g.skills).filter((s) => (chosen ? chosen.includes(s.name) : s.ticked));
  Object.assign(ui, { roadmap: map, choosing: false, ticked: new Set(ticked.map((s) => s.name)) });
}

/** The report of the home page: the one that was opened last, or else the newest one. */
const reportAtHome = () => {
  const ready = ui.start.reports.filter((r) => r.is_done);
  return ready.find((r) => r.id === +lastReport()) || ready[0];
};

async function open() {
  clearTimeout(timer);
  if ($("#drawer").open) $("#drawer").close();
  const visit = ++visits, to = place(), start = clicked?.isConnected ? clicked : null;
  clicked = null;
  if (to.page === "home") return openHome(visit);
  if (isReportPage(to.page) && !to.id) {
    const id = lastReport() || (await api(`${API}/start`).catch(() => ({ reports: [] }))).reports.find((r) => r.is_done)?.id;
    if (visit !== visits) return;
    if (id) return replace(`#${to.page}/${id}`);
  }
  const isKnown = isReportPage(to.page) || OTHER_PAGES[to.page];
  if (!isKnown) return replace("#home");
  if (shown === "home") flight.leave(start);
  Object.assign(ui, { status: "", all: false, ...(to.page === "ads" ? {} : { search: "", used: true }) });
  let html;
  try {
    await load(to);
    if (visit !== visits) return;
    html = write(to);
  } catch (problem) {
    if (visit !== visits) return;
    if (isReportPage(to.page)) forgetReport();
    ui.report = null;
    html = problemPage(problem);
  }
  if (shown !== "home") flight.turn(start);
  show(to, html);
  scrollTo(0, 0);
  $("h1", view).focus({ preventScroll: true });
}
function replace(address) {
  history.replaceState(null, "", address);
  return open();
}
function write({ page, id }) {
  if (!isReportPage(page)) return OTHER_PAGES[page]();
  if (!id) return noReportPage();
  return ui.report.is_done ? reportPage(page) : waitingPage();
}

/** Puts the page into the window. flight.js brings it to life. */
function show(to, html = write(to)) {
  const isReport = isReportPage(to.page) && ui.report?.is_done;
  shown = to.page;
  view.innerHTML = html + footer();
  if (isReport && $("#orbit").dataset.report !== to.id) {
    $("#orbit").innerHTML = menu(to.id);
    $("#orbit").dataset.report = to.id;
  }
  $("#orbit").hidden = !isReport;
  for (const link of $$("#orbit a")) link.ariaCurrent = link.dataset.page === to.page ? "page" : null;
  finishTitle(to.page);
  if (to.page === "cv" && ui.cv) allowStart();
  if ($(".phases", view)) {
    showProgress();
    if (ui.report.is_running) watch(visits);
  }
  flight.show();
}
/** The open page again, after a click on it. The ring stays. */
function render(focus) {
  clearTimeout(timer);
  show(place());
  if (focus) $(focus)?.focus({ preventScroll: true });
}
const put = (selector, html) => { $(selector).innerHTML = html; };

async function openHome(visit) {
  const before = shown;
  try {
    await load({ page: "home" });
    const report = reportAtHome();
    if (report) await loadReport(report.id);
    if (visit !== visits) return;
    const html = homePage(ui.start, report && ui.report, ui.roadmap);
    $("#start").hidden = false;
    if (html !== homeText) {
      $("#start").innerHTML = homeText = html;
      sky.resetWay();
      sky.build();
    }
  } catch (problem) {
    if (visit !== visits) return;
    if (!before) flight.turn(null);
    shown = "problem";
    view.innerHTML = problemPage(problem) + footer();
    return flight.show();
  }
  shown = "home";
  finishTitle("home");
  if (before && before !== "home") flight.back(before, () => focusHome(before));
  else flight.showHome();
  if (ui.start.reports.some((r) => r.is_running)) watchHome(visit);
}
/** Back at the circle where the user came from. */
const focusHome = (page) => ($(`#start [data-circle="${page}"]`) || $("#start h1")).focus({ preventScroll: true });

/** A report that is being made shows its numbers when it is ready. */
function watchHome(visit) {
  timer = setTimeout(async () => {
    const start = await api(`${API}/start`).catch(() => ui.start);
    if (visit !== visits) return;
    if (start.reports.some((r) => r.is_running)) return watchHome(visit);
    const made = start.reports.find((r) => r.is_done);
    if (made) rememberReport(made.id);
    openHome(visit);
  }, 2000);
}

function finishTitle(page) {
  const link = (name, text, symbol) => `<a href="#${name}" ${name === page ? 'aria-current="page"' : ""}>${icon(symbol)}<span>${text}</span></a>`;
  put("#bar", `<a class="brand" href="#home">
      <svg viewBox="0 0 48 48" aria-hidden="true"><path d="M6 27L17 38L39 12M27 9H42V24"/></svg>Uptick</a>
    ${IS_DEMO ? `<a class="demo" href="/" title="Leave the demo">Demo${icon("close")}<span class="sr">Leave the demo</span></a>` : ""}
    <nav class="caps" aria-label="Main menu">${link("new", "New report", "plus")}${link("reports", "Reports", "reports")}${link("model", "AI model", "model")}</nav>`);
  document.title = page === "home" ? "Uptick" : `${$("h1", view).textContent.trim()} · Uptick`;
}

// ---- A report that is being made ----
function showProgress() {
  const p = ui.report, { now, texts, percent, symbol } = progress(), slot = $(".slot", view);
  slot.dataset.share = percent / 100;
  if (slot.dataset.symbol !== symbol) {
    slot.dataset.symbol = symbol;
    $(".icon", slot).outerHTML = icon(symbol);
  }
  $("[role=progressbar]", view).ariaValueNow = percent;
  $$(".phases li", view).forEach((one, i) => {
    const state = i < now ? "past" : i === now && p.is_running ? "now" : "later";
    one.className = state;
    $(".disc", one).toggleAttribute("data-light", state === "now");
    $("small", one).textContent = texts[i];
  });
  put("#log", p.messages.map((m) => `<li>${esc(m)}</li>`).join("") || "<li>Nothing yet</li>");
  const stop = $("#stop");
  if (stop) {
    stop.disabled = p.is_stopping || percent === 100;
    if (p.is_stopping) stop.textContent = "Stopping";
  }
}
function watch(visit, wasLost) {
  timer = setTimeout(async () => {
    let isLost = false;
    try {
      const now = await api(ofReport("/progress"));
      if (visit !== visits) return;
      if (wasLost) put("#alert", ""); // the app answers again, for example after the computer was asleep
      if (!now.is_done && !now.is_running) return open(); // it stopped
      ui.report = { ...now, is_done: false, is_running: true }; // the report itself comes with open()
      showProgress();
      flight.show();
      if (now.is_done) return void (timer = setTimeout(open, still.matches ? 0 : 1000)); // the last step lights up
    } catch (problem) {
      isLost = true;
      if (visit === visits && !wasLost) fail(problem);
    }
    if (visit === visits) watch(visit, isLost);
  }, 1000);
}

// ---- What a button does ----
async function busy(button, text, work) {
  const before = button.innerHTML;
  button.disabled = true;
  button.innerHTML = `<span class="spinner"></span>${text}`;
  if ($("#alert")) put("#alert", "");
  try {
    return await work();
  } catch (problem) {
    if (button.isConnected) fail(problem);
  } finally {
    if (button.isConnected) {
      button.disabled = false;
      button.innerHTML = before;
    }
  }
}
async function checkCv(button) {
  const { form } = ui, body = new FormData();
  if (form.file) body.append("file", form.file);
  for (const name of ["job", "country", "level"]) body.append(name, form[name]);
  await busy(button, "Reading your CV, up to one minute", async () => {
    const cv = await api(`${API}/cv`, body);
    Object.assign(ui, { cv, removed: new Set(), source: "saved", plan: "agent" });
    ui.limits = { max_credits: mostCredits(), max_requests: 40 };
    ui.saved = (await api(`${API}/cv/${cv.id}/saved-ads`, {})).saved;
    if (place().page === "new") go("#cv");
  });
}
const makeRoadmap = (button, skills, fresh) => busy(button, "Writing the topics, about one minute", async () => {
  setRoadmap(await api(ofReport("/roadmap"), { skills, fresh }));
  render("#your-roadmap");
  $("#your-roadmap").scrollIntoView({ behavior: still.matches ? "auto" : "smooth" });
});
const newChoice = (service) => {
  const s = ui.services.services.find((x) => x.id === service);
  return { service, key: "", address: s.address, reader_model: s.reader_model, agent_model: s.agent_model };
};
const actions = {
  open: () => open(),
  make: (b) => busy(b, "Starting", async () => {
    const mode = ui.saved && ui.source === "saved" ? "saved" : ui.plan;
    const { id } = await api(`${API}/reports`, { cv: ui.cv.id, removed: [...ui.removed], mode, ...ui.limits });
    go(`#report/${id}`);
  }),
  stop: (b) => busy(b, "Stopping", () => api(ofReport("/stop"), {})),
  continue: (b) => busy(b, "Starting", async () => { await api(ofReport("/continue"), {}); open(); }),
  global: (b) => busy(b, "Go global", async () => {
    const g = await api(ofReport("/global"));
    openPanel("Go global", `<p>A separate report for ${esc(g.market)}.</p><div class="stack">
      ${g.saved ? `<button class="btn go" data-act="global-saved">Use ${g.saved.count} saved ads · free</button>` : ""}
      ${g.can_search ? `<button class="btn ${g.saved ? "" : "go"}" data-act="global-search">Search · at most ${g.max_requests} JSearch requests</button>` : '<p class="mut">The search needs a JSearch key.</p>'}</div><div id="panel-alert"></div>`);
  }),
  "global-saved": () => goGlobal(true),
  "global-search": () => goGlobal(false),
  info: openInfo,
  close: () => $("#drawer").close(),
  all: () => { ui.all = !ui.all; showSkills("[data-act=all]"); },
  plan: (b) => makeRoadmap(b, [...ui.ticked], false),
  again: (b) => makeRoadmap(b, ui.roadmap.roadmap.items.filter((x) => !x.is_extra).map((x) => x.skill), true),
  choose: () => { ui.choosing = true; render("#your-roadmap"); },
  back: () => { ui.choosing = false; render("#your-roadmap"); },
  five: () => {
    ui.ticked = new Set(ui.roadmap.order.filter((name) => ui.ticked.has(name)).slice(0, ui.roadmap.start_with));
    put("#roadmap-part", choice());
    $("[data-act=plan]").focus();
  },
  test: (b) => busy(b, "Testing", async () => {
    $("#result").textContent = "";
    const result = await api("/api/ai/test", ui.ai);
    if (!$("#result")) return;
    $("#result").textContent = result.text;
    if (result.problems.length) put("#alert", note(esc(result.problems.join(" · "))));
  }),
  save: (b) => busy(b, "Saving", async () => {
    ui.services = await api("/api/ai", ui.ai);
    ui.ai = newChoice(ui.ai.service);
    render("[data-act=save]");
    toast("Saved");
  }),
  link: () => toast("Demo ads have no real page."),
};
async function goGlobal(saved) {
  try {
    const { id } = await api(ofReport("/global"), { saved });
    $("#drawer").close();
    go(`#report/${id}`);
  } catch (problem) {
    fail(problem, $("#panel-alert"));
  }
}

/** Only the list changes, so the ring and the place on the page stay. */
function showSkills(focus) {
  put("#skills", skillList(ui.report, place().page));
  for (const row of $$("[data-status]")) row.ariaPressed = row.dataset.status === ui.status;
  $(focus)?.focus();
}
function openAd(id) {
  ui.ad = id;
  const ad = ui.report.ads.find((one) => one.id === id);
  for (const one of $$("[data-ad]")) one.ariaPressed = +one.dataset.ad === id;
  if (narrow.matches) openPanel("Job ad", adDetail(ad));
  else put("#ad", adDetail(ad));
}
/** The ads behind "Strong", "Medium" or "Low". A second click shows all ads again. */
function chooseBand(band) {
  const { page, match } = place(), id = ui.report.id;
  Object.assign(ui, { used: true, ad: null });
  if (page !== "ads") return go(`#ads/${id}?match=${band}`);
  history.replaceState(null, "", `#ads/${id}${band === match ? "" : `?match=${band}`}`);
  put("#ads", adList());
  for (const row of $$("[data-band]")) row.ariaPressed = row.dataset.band === place().match;
}
async function changeTitle(title) {
  if (!ui.removed.delete(title)) ui.removed.add(title);
  put("#titles", titles());
  $(`[data-title="${CSS.escape(title)}"]`).focus();
  try {
    ui.saved = (await api(`${API}/cv/${ui.cv.id}/saved-ads`, { removed: [...ui.removed] })).saved;
    if ($("#cost")) put("#cost", cost());
    allowStart();
  } catch (problem) {
    fail(problem);
  }
}
/** A search needs at least one request or credit. */
function allowStart() {
  const button = $("[data-act=make]");
  if (!button) return;
  const { sources } = ui.cv, { max_credits: credits, max_requests: requests } = ui.limits, isSearch = !ui.saved || ui.source === "search";
  button.disabled = isSearch && !(sources.includes("TheirStack") && credits > 0) && !(sources.includes("JSearch") && requests > 0);
}
function takeFile(chosen) {
  ui.form.file = chosen;
  render("#file");
}

// ---- Clicks, keys and fields ----
document.addEventListener("click", (event) => {
  const { target } = event;
  if (target === $("#drawer")) return $("#drawer").close();
  if (target.closest(".skip")) { event.preventDefault(); return $("#main").focus(); }
  // A flight starts at the circle or at the number that was clicked.
  clicked = target.closest("a")?.querySelector(".disc, b") ?? null;
  const b = target.closest("button");
  if (!b) return;
  const d = b.dataset;
  if (d.act) actions[d.act](b);
  else if (d.skill) openSkill(d.skill, "next" in d);
  else if (d.insight) openInsight(+d.insight);
  else if (d.open) {
    const ad = ui.report.ads.find((x) => x.id === +d.open);
    Object.assign(ui, { used: ad.used, search: "", ad: ad.id });
    $("#drawer").close();
    go(`#ads/${ui.report.id}`);
  } else if (d.band) chooseBand(d.band);
  else if (d.status) { ui.status = ui.status === d.status ? "" : d.status; showSkills(); }
  else if (d.level) { ui.form.level = d.level; for (const x of $$("[data-level]")) x.ariaPressed = x === b; }
  else if (d.title) changeTitle(d.title);
  else if (d.source) { ui.source = d.source; put("#cost", cost()); $(`[data-source=${d.source}]`).focus(); allowStart(); }
  else if ("used" in d) { Object.assign(ui, { used: !!d.used, ad: null }); render(`[data-used="${d.used}"]`); }
  else if (d.ad) openAd(+d.ad);
});
document.addEventListener("pointerdown", (event) => { if (!event.target.closest("[href='#home']")) flight.skip(); });
document.addEventListener("submit", (event) => { event.preventDefault(); checkCv($("#check")); });
document.addEventListener("input", ({ target: t }) => {
  if (t.id === "job") ui.form.job = t.value;
  if (t.dataset.ai) ui.ai[t.dataset.ai] = t.value;
  if (t.dataset.limit) { ui.limits[t.dataset.limit] = Math.min(+t.max, Math.max(0, Math.floor(+t.value || 0))); allowStart(); }
  if (t.id === "search") { ui.search = t.value; put("#ads", adList()); }
});
document.addEventListener("change", async ({ target: t }) => {
  if (t.id === "file" && t.files[0]) takeFile(t.files[0]);
  if (t.id === "country") ui.form.country = t.value;
  if (t.id === "plan") ui.plan = t.value;
  if (t.dataset.limit) t.value = ui.limits[t.dataset.limit];
  if (t.name === "service") { ui.ai = newChoice(t.value); render(`[value="${t.value}"]`); }
  if (t.dataset.pick) {
    if (t.checked) ui.ticked.add(t.dataset.pick);
    else ui.ticked.delete(t.dataset.pick);
    put("#roadmap-part", choice());
    $(`[data-pick="${CSS.escape(t.dataset.pick)}"]`).focus();
  }
  if (t.id === "other") {
    try {
      ui.compare = t.value ? { id: +t.value, ...(await api(ofReport(`/compare/${t.value}`))) } : null;
      put("#compare > div", comparing(ui.report));
      $("#other").focus();
    } catch (problem) {
      fail(problem);
    }
  }
});
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || $("#drawer").open || shown === "home" || event.target.closest("input, select")) return;
  go("#home");
});
for (const kind of ["dragover", "dragleave", "drop"]) document.addEventListener(kind, (event) => {
  event.preventDefault(); // a file beside the field must not open in the browser
  const zone = event.target.closest?.("#drop");
  $("#drop")?.classList.toggle("over", kind === "dragover" && !!zone);
  if (kind === "drop" && zone && event.dataTransfer.files[0]) takeFile(event.dataTransfer.files[0]);
});

let resized;
addEventListener("resize", () => {
  clearTimeout(resized);
  resized = setTimeout(() => {
    homeText = shown === "home" ? homeText : ""; // it is drawn again on the way back
    if (shown === "home") sky.build();
    flight.drawNight();
  }, 120);
});
addEventListener("hashchange", open);
history.scrollRestoration = "manual";
document.fonts.ready.then(() => {
  flight.drawNight();
  if (!still.matches) requestAnimationFrame(flight.run);
  open();
});
