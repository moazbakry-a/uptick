// The seven pages of a report. All numbers come from Python. This file only shows them.
import { CIRCLES, IS_DEMO, $, disc, esc, icon, note } from "./parts.js";
import { ofReport, place, ui } from "./state.js";
import { fold, ring, top } from "./pages.js";

const LABEL = { found: "Found", improve: "To improve", none: "Not found" };
const BAND = { strong: "Strong", medium: "Medium", low: "Low" };
const TOP_SKILLS = 10; // before "Show all"

const mark = (status) => `<i class="mark ${status}"></i>`;
const tag = (status) => `<span class="tag">${mark(status)}${LABEL[status]}</span>`;
const quote = (text) => `“<bdi>${esc(text)}</bdi>”`;
const ofAds = (share) => (share.endsWith("%") ? `${share} of the ads` : `${share.replace(" ads", "")} ads`);
const under = (text) => `<p class="mut under" data-in>${text}</p>`;
const kicker = (r) => `${esc(r.job)} · ${esc(r.market)} · ${r.level}`;
const file = (name, label, path) => `<a class="btn small" href="${ofReport(path)}" download>${icon("down")}${label}<span class="sr"> ${name}</span></a>`;
const nameOf = (page) => CIRCLES.find(([id]) => id === page)[1];

/** The small menu at the top: the seven circles of the home page. */
export const menu = (id) => CIRCLES.map(([page, name]) => `<a href="#${page}/${id}" data-page="${page}">${disc(page)}<span>${name}</span></a>`).join("");

/** A row beside the ring: a name, a number and a bar. The light flows to the bar. */
const row = ({ id, name, more = "", value, look, width, attributes }) => `
  <button class="row" ${attributes} data-in>
    <span class="between"><span>${name}<small>${more}</small></span><span class="amount">${value}</span></span>
    <span class="track" data-light><i class="${look ?? id}" style="width:${width}%" data-fill></i></span>
  </button>`;
const bandRows = (r, pressed) => r.bands.map((b) => row({
  id: b.id, name: BAND[b.id], more: b.range, value: `${b.ads} ads`, width: b.width,
  attributes: `data-band="${b.id}" ${pressed === null ? "" : `aria-pressed="${pressed === b.id}"`} aria-label="${BAND[b.id]} match, ${b.range}: ${b.ads} ads"`,
})).join("");
const statusRows = (groups) => groups.map((g) => row({
  id: g.id, name: LABEL[g.id], value: g.count, width: g.width, attributes: `data-status="${g.id}" aria-pressed="${ui.status === g.id}"`,
})).join("");

// ---- Match score ----
function scorePage(r) {
  const { match, nice } = r;
  const isSmall = r.ads_used < r.few_ads;
  return `${top({
    ring: ring("report", r.circles.report, (match.percent ?? 0) / 100, "Match score"), under: under(`Required skills · ${match.ads} ads`),
    kicker: kicker(r), title: `Match score <button class="icon-btn" data-act="info" aria-label="About the match score">${icon("info")}</button>`,
    tools: `${file("of the report", "PDF", "/report.pdf")}${file("file of the report", "Notion", "/report.md")}`,
    content: `<p class="mut facts-line" data-in>${r.ads_used} ads · ${r.confidence} confidence · ${r.date}</p>
      ${isSmall ? `<div data-in>${note(esc(r.ads_used ? r.warning : r.result), r.can_go_global ? '<button class="btn" data-act="global">Go global</button>' : "")}</div>` : ""}
      ${r.ads_used ? `<h2 class="caps" data-in>Your match by ad</h2><div class="rows">${bandRows(r, null)}</div>` : ""}`,
  })}
  ${r.ads_used ? `<div class="pair">
    <a class="frame link" href="#nice/${r.id}" data-in><h2 class="caps">Nice to have</h2><p class="serif big">${esc(r.circles.nice)}</p>${nice.percent === null ? "" : `<span class="track"><i class="nice" style="width:${nice.percent}%"></i></span>`}<small>${nice.ads} ads</small></a>
    <section class="frame" data-in><h2 class="caps">Learn first</h2>${r.learn_first.length ? `<div class="three">${r.learn_first.map((x) => `<button data-skill="${esc(x.name)}"><span>${esc(x.name)}</span>${gain(x)}<small>Required in ${ofAds(x.required)}</small></button>`).join("")}</div>` : "<p>Your CV shows all required skills.</p>"}</section>
  </div>` : ""}
  ${fold("How it was made", madeBy(r), "made")}
  ${r.others.length ? fold("Compare", comparing(r), "compare") : ""}`;
}
const gain = (x) => (x.then === null ? "" : `<span class="serif big">${x.now}% <span aria-label="to">→</span> <em>${x.then}%</em></span>`);

const madeBy = (r) => `<ol class="numbered">${r.steps.map((s) => `<li>${esc(s.what)}<small>${esc(s.reason)} ${esc(s.result)}</small></li>`).join("")}</ol>
  <dl class="facts">${r.ai ? `<dt>AI</dt><dd>${esc(r.ai)}</dd>` : ""}${r.notes.length ? `<dt>Ads</dt><dd>${esc(r.notes.join(" "))}</dd>` : ""}${r.dropped ? `<dt>Check</dt><dd>${esc(r.dropped)}</dd>` : ""}</dl>`;

export function comparing(r) {
  const { compare: c } = ui, heads = ["Skill", "This report", "Your CV", "The other report", "Your CV"];
  return `<label class="field"><span>Compare with</span><select id="other"><option value="">Choose a report</option>${r.others.map((o) => `<option value="${o.id}" ${c?.id === o.id ? "selected" : ""}>${esc(o.title)}</option>`).join("")}</select></label>
    ${c ? `<dl class="facts"><dt>This report</dt><dd>${esc(c.this)}</dd><dt>The other report</dt><dd>${esc(c.other)}</dd></dl>
    <div class="wide" tabindex="0" role="region" aria-label="Both reports"><table><thead><tr>${heads.map((h) => `<th scope="col">${h}</th>`).join("")}</tr></thead><tbody>${c.rows.map((cells) => `<tr>${cells.map((cell) => `<td>${esc(cell)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>` : ""}`;
}

// ---- Skills, Nice to have and Next level: the same page with other skills ----
const LISTS = {
  skills: (r) => ({ skills: r.skills.filter((s) => s.is_tool), empty: "No skills in these ads.", facts: `${r.ads_used} ads`, more: otherRequirements(r) }),
  nice: (r) => ({ skills: r.skills.filter((s) => s.is_tool && s.nice_width).sort((a, b) => b.nice_width - a.nice_width), empty: "No nice-to-have skills in these ads.", facts: `${r.nice.ads} ads`, share: (r.nice.percent ?? 0) / 100 }),
  next: ({ next }) => ({ skills: next?.skills ?? [], empty: "Not enough ads of the next level.", facts: next ? `${next.level} level · ${next.years} · ${next.ads} ads · not in your score` : "" }),
};
function skillPage(r, page) {
  const { skills, empty, facts, more = "", share = 1 } = LISTS[page](r);
  return `${top({
    look: "list-page", ring: ring(page, r.circles[page], share, nameOf(page)),
    under: skills.length ? `<div class="rows">${statusRows(r.in_cv[page])}</div>` : "",
    kicker: kicker(r), title: nameOf(page),
    content: `<p class="mut facts-line" data-in>${facts}</p><div id="skills" data-in>${skills.length ? skillList(r, page) : `<p>${empty}</p>`}</div>${more}`,
  })}`;
}
export function skillList(r, page) {
  const all = LISTS[page](r).skills.filter((s) => !ui.status || s.status === ui.status), list = ui.all ? all : all.slice(0, TOP_SKILLS);
  const isNice = page === "nice", most = isNice ? Math.max(...all.map((s) => s.nice_width)) : 100;
  const bar = (s) => {
    const required = !isNice && s.required_width ? `<i class="${s.status}" style="width:${s.required_width}%"></i>` : "";
    const nice = s.nice_width ? `<i class="${s.status} nice" style="width:${(s.nice_width * 100) / most}%"></i>` : "";
    return `<button data-skill="${esc(s.name)}" ${page === "next" ? "data-next" : ""} aria-label="${esc(s.name)}: ${LABEL[s.status]}, required ${s.required}, nice to have ${s.nice}">
      <span class="name">${mark(s.status)}${esc(s.name)}</span><span class="bar">${required}${nice}</span>${isNice ? "" : `<span class="v">${s.required}</span>`}<span class="v mut">${s.nice}</span></button>`;
  };
  return `<div class="bars ${isNice ? "one" : ""}">
    <div class="head"><span></span><span class="key">${isNice ? "" : '<i class="found"></i>Required'} <i class="found nice"></i>Nice to have</span>${isNice ? "" : '<span class="v">Required</span>'}<span class="v">Nice to have</span></div>
    ${list.map(bar).join("") || "<p>No skills here.</p>"}</div>
    ${all.length > TOP_SKILLS ? `<button class="btn under" data-act="all">${ui.all ? "Show fewer" : `Show all ${all.length}`}</button>` : ""}`;
}
function otherRequirements(r) {
  const list = r.skills.filter((s) => !s.is_tool).sort((a, b) => b.mentions.length - a.mentions.length);
  if (!list.length) return "";
  return fold("Other requirements", `<ul class="lines">${list.map((s) => `<li><button class="between" data-skill="${esc(s.name)}"><span>${esc(s.name)}<small>${s.kind} · ${ofAds(s.mentioned)}</small></span>${tag(s.status)}</button></li>`).join("")}</ul>`, "others");
}

// ---- Insights ----
function insightsPage(r) {
  return `${top({
    ring: ring("insights", r.circles.insights, 1, "Insights"), under: under(`from ${r.ads_used} ads`), kicker: kicker(r), title: "Insights",
    content: r.insights.length
      ? `<ul class="insights">${r.insights.map((x, n) => `<li data-in data-light><p>${esc(x.text)}</p><p class="todo">${esc(x.action)}</p><button class="more" data-insight="${n}">${esc(x.found_in)}</button></li>`).join("")}</ul>`
      : "<p data-in>No insights in this report.</p>",
  })}
  ${r.checks.length ? `<section class="frame" data-in><h2 class="caps">Your CV</h2><ul class="checks">${r.checks.map((c) => `<li>${icon("warn")}<span>${esc(c.name)}<small>${esc(c.note)}</small></span></li>`).join("")}</ul></section>` : ""}`;
}

// ---- Job ads ----
function adsPage(r) {
  const number = r.ads.filter((ad) => ad.used === ui.used).length;
  const kind = (used, name) => `<button data-used="${used}" aria-pressed="${ui.used === !!used}">${name}</button>`;
  return top({
    look: "list-page ads-page", ring: ring("ads", String(number), 1, "Job ads"),
    under: `${under(ui.used ? "approved" : "left out")}${ui.used ? `<div class="rows">${bandRows(r, place().match)}</div>` : ""}`,
    kicker: kicker(r), title: "Job ads",
    content: `<div class="filters" data-in><div class="seg" role="group" aria-label="Ads">${kind("1", "Approved")}${kind("", "Left out")}</div><input type="search" id="search" aria-label="Search ads" placeholder="Search" value="${esc(ui.search)}"></div>
      <div class="ads" id="ads" data-in>${adList()}</div>`,
  });
}
export function adList() {
  const word = ui.search.toLowerCase(), match = ui.used ? place().match : "";
  const list = ui.report.ads.filter((ad) => ad.used === ui.used && (!match || ad.band === match))
    .filter((ad) => [ad.title, ad.company, ad.place, ad.reason].join(" ").toLowerCase().includes(word));
  const current = list.find((ad) => ad.id === ui.ad) || list[0];
  if (!current) return "<p>No ads found.</p>";
  return `<div class="adlist frame">${list.map((ad) => `<button data-ad="${ad.id}" aria-pressed="${ad === current}"><b><bdi>${esc(ad.title)}</bdi></b><span class="serif">${ad.used ? (ad.match === null ? "–" : ad.match + "%") : ""}</span><small>${esc(ad.company)} · ${esc(ad.place)}</small></button>`).join("")}</div>
    <section class="frame" id="ad" tabindex="-1">${adDetail(current)}</section>`;
}
export function adDetail(ad) {
  const part = (title, required, percent) => {
    const asked = ui.report.skills.filter((s) => s.is_tool).flatMap((s) => s.mentions.filter((m) => m.ad === ad.id && m.required === required).map((m) => ({ ...s, quote: m.quote })));
    return asked.length ? `<h3 class="between caps"><span>${title}</span><b class="serif">${percent}%</b></h3><ul class="asked">${asked.map((x) => `<li><span>${esc(x.name)}<small>${quote(x.quote)}</small></span>${tag(x.status)}</li>`).join("")}</ul>` : "";
  };
  const asked = ad.used ? part("Required", true, ad.match) + part("Nice to have", false, ad.nice) || "<p>No skills in this ad.</p>" : "";
  const link = (address, name) => `<a class="btn small" href="${esc(address)}" target="_blank" rel="noopener noreferrer">${name}</a>`;
  const links = IS_DEMO ? '<button class="btn small" data-act="link">Open the ad</button>' : ad.links.map((address, n) => link(address, n ? `Link ${n + 1}` : "Open the ad")).join("");
  return `<h2 class="serif"><bdi>${esc(ad.title)}</bdi></h2><p class="mut">${esc(ad.company)} · ${esc(ad.place)} · ${ad.date}${ad.closed ? " · closed" : ""} · ${esc(ad.source)}</p>
    <p class="reason">${esc(ad.reason)}</p>${asked}<div class="tools">${links}</div>`;
}

// ---- Learn first, with the roadmap ----
function roadmapPage(r) {
  const map = ui.roadmap, isChoice = !map.roadmap || ui.choosing;
  const asked = (name) => r.skills.find((s) => s.name === name).required_width; // without a score, the bar shows how many ads ask for it
  const rows = r.learn_first.map((x) => `<button class="row" data-skill="${esc(x.name)}" data-in>
      <span class="between"><span>${esc(x.name)}<small>Required in ${ofAds(x.required)}</small></span>${gain(x)}</span>
      <span class="track" data-light>${x.then === null ? `<i class="medium" style="width:${asked(x.name)}%" data-fill></i>` : `<i class="now" style="width:${x.width_now}%"></i><i class="strong" style="width:${x.width_more}%" data-fill></i>`}</span></button>`);
  return `${top({
    ring: ring("roadmap", r.circles.roadmap, 1, "Learn first"), under: r.learn_first[0]?.then ? under("raises your score most") : "",
    kicker: kicker(r), title: "Learn first",
    content: rows.length ? `<div class="rows">${rows.join("")}</div>` : `<p data-in>${r.skills.length ? "Your CV shows all required skills." : "No skills in these ads."}</p>`,
  })}
  <section id="roadmap-part" class="roadmap-part" aria-labelledby="your-roadmap">${isChoice ? choice() : finished(map.roadmap)}</section>`;
}
const heading = (tools, text = "") => `<div class="between heading" data-in><div><h2 class="serif" id="your-roadmap" tabindex="-1">Your roadmap</h2>${text}</div><div class="tools">${tools}</div></div>`;

export function choice() {
  const map = ui.roadmap, all = map.groups.flatMap((g) => g.skills);
  if (!all.length) return `${heading("")}<p data-in>Your CV shows all skills that the ads often ask for.</p>`;
  const tools = `${map.roadmap ? '<button class="btn" data-act="back">Back</button>' : ""}<button class="btn go" data-act="plan" ${ui.ticked.size ? "" : "disabled"}>Create roadmap</button>`;
  const pick = (s) => `<label class="pick"><input type="checkbox" data-pick="${esc(s.name)}" ${ui.ticked.has(s.name) ? "checked" : ""}><span>${esc(s.name)}<small>${esc(s.why)}</small></span></label>`;
  return `${heading(tools)}
    ${ui.ticked.size > map.start_with ? `<div class="note calm" role="note">${icon("info")}<span>Better start with ${map.start_with} skills or fewer.</span><button class="btn small" data-act="five">Pick the top ${map.start_with}</button></div>` : ""}
    <div class="groups">${map.groups.map((g) => `<fieldset class="frame" data-in><legend class="caps">${esc(g.title)}</legend>${g.skills.map(pick).join("")}</fieldset>`).join("")}</div>`;
}
function finished(map) {
  const tools = `<button class="btn small" data-act="choose">Change skills</button>${file("of the roadmap", "PDF", "/roadmap.pdf")}${file("file of the roadmap", "Notion", "/roadmap.csv")}`;
  const item = (x, i) => `<li data-in><span class="disc serif"><b>${i + 1}</b></span><div class="frame">
      <div class="between"><h3 class="serif">${esc(x.skill)}</h3><small>${esc(x.why)}</small></div>
      ${x.hints.map((h) => `<p class="mut">${esc(h)}</p>`).join("")}
      <ul class="topics">${x.topics.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>
      ${x.skip.length ? `<p class="mut">Skip for now: ${esc(x.skip.join(", "))}</p>` : ""}</div></li>`;
  return `${heading(tools, `<p class="mut">Goal: ${esc(map.goal)}</p>`)}
    ${map.problems.length ? `<div class="note" role="alert">${icon("warn")}<div><b>The AI made mistakes.</b> The app removed the wrong parts.<ul>${map.problems.map((p) => `<li>${esc(p)}</li>`).join("")}</ul></div><button class="btn small" data-act="again">Try again</button></div>` : ""}
    <ol class="path">${map.items.map(item).join("")}</ol>
    ${map.known.length ? fold("You already know", map.known.map((t) => `<p>${esc(t)}</p>`).join("")) : ""}`;
}

const PAGES = { report: scorePage, ads: adsPage, skills: skillPage, nice: skillPage, insights: insightsPage, roadmap: roadmapPage, next: skillPage };
export const reportPage = (page) => PAGES[page](ui.report, page);

// ---- The panel on the right ----
export function openPanel(title, body) {
  const panel = $("#drawer");
  panel.innerHTML = `<div class="between"><h2 class="serif" id="drawer-title">${title}</h2><button class="icon-btn" data-act="close" aria-label="Close">${icon("close")}</button></div>${body}`;
  if (!panel.open) panel.showModal();
  panel.scrollTop = 0;
}
const adLine = (ad, sentence = "") => `<li>${sentence ? `<p>${quote(sentence)}</p>` : ""}<button class="more" data-open="${ad.id}"><bdi>${esc(ad.title)}</bdi> · ${esc(ad.company)}</button><small>${esc(ad.place)} · ${ad.date}</small></li>`;

/** Every number leads to its ads: here are the sentences behind a skill, from the CV and from each ad. */
export function openSkill(name, isNext) {
  const r = ui.report, s = (isNext ? r.next.skills : r.skills).find((x) => x.name === name);
  const section = (title, required) => {
    const said = new Map(s.mentions.filter((m) => m.required === required).map((m) => [m.ad, m.quote])), ads = r.ads.filter((ad) => said.has(ad.id)); // the newest first
    return ads.length ? `<section data-required="${required}"><h3 class="caps">${title} <small>${ads.length} of ${s.total} ads</small></h3><ul class="sentences">${ads.map((ad) => adLine(ad, said.get(ad.id))).join("")}</ul></section>` : "";
  };
  const inCv = s.cv ? quote(s.cv) : s.status === "none" ? "Not found in your CV" : "Found in your CV";
  openPanel(esc(s.name), `${tag(s.status)}
    <h3 class="caps">Your CV</h3><p class="said" id="cv-says">${inCv}</p>${s.tip ? `<p class="todo">${esc(s.tip)}</p>` : ""}
    ${s.status === "improve" && s.ad ? `<h3 class="caps">Most ads ask for more</h3><p class="said" id="ad-says">${quote(s.ad)}</p>` : ""}
    ${section("Required", true)}${section("Nice to have", false)}`);
}
export function openInsight(number) {
  const x = ui.report.insights[number], ids = new Set(x.ads);
  openPanel(esc(x.skills?.join(" and ") || "Ads behind this insight"), `<p>${esc(x.text)}</p><h3 class="caps">${x.ads.length} ads</h3><ul class="sentences">${ui.report.ads.filter((ad) => ids.has(ad.id)).map((ad) => adLine(ad)).join("")}</ul>`);
}
export function openInfo() {
  const [x] = ui.report.learn_first;
  openPanel("Match score", `<ol class="numbered">
    <li>Each ad<small>Required skills in your CV ÷ all required skills in the ad. “To improve” counts half.</small></li>
    <li>All approved ads<small>The average of these results.</small></li>
    ${x?.then ? `<li>${x.now}% → ${x.then}%<small>Your score if this one skill was in your CV.</small></li>` : ""}</ol>
    <p class="mut">Only skills and tools count. It is not your chance of getting the job.</p>`);
}
