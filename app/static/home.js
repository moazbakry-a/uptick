// The home page: the brain with its seven circles, the five steps, and the way of the roadmap.
// sky.js draws the light behind it.
import { CIRCLES, IS_DEMO, disc, esc, footer } from "./parts.js";

const STEPS = [
  ["check", "Check", "Common problems in your CV."],
  ["collect", "Collect", "Recent ads for your job."],
  ["analyze", "Analyze", "The skills each ad asks for."],
  ["match", "Match", "One score from all ads."],
  ["learn", "Learn", "A roadmap for the gaps."],
];
const SHOWN = 2; // reports in the frame

/** `report` is the report behind the circles, and `roadmap` its way. Both are missing at the start. */
export function homePage(start, report, roadmap) {
  return `<div class="sky"><canvas id="sky" aria-hidden="true"></canvas><div class="wrap">
    <section class="hero">
      <div class="left">
        <div>
          <h1 class="serif" tabindex="-1">Your CV<br>meets<br>the market</h1>
          <div class="rule"></div>
          <p class="sub caps">Find the gap. Close it.</p>
          <div class="row-of-buttons"><a class="btn go" href="#new">New report</a>${IS_DEMO ? '<a class="btn" href="/">Leave the demo</a>' : '<a class="btn" href="/?demo=1">Try the demo</a>'}</div>
        </div>
        ${start.reports.length ? reports(start.reports, report) : ""}
      </div>
      <nav class="stage" id="stage" aria-label="${report ? "Your report" : "What a report shows"}">${CIRCLES.map((one, i) => circle(one, i, report)).join("")}</nav>
    </section>
    <ol class="five" id="steps">${STEPS.map(([symbol, name, text]) => `<li>${disc(symbol)}<h2 class="caps">${name}</h2><p>${text}</p></li>`).join("")}</ol>
    ${report && roadmap.stops.length ? way(report, roadmap) : ""}
    ${footer()}
  </div></div>`;
}

/** Without a report, there is no number, and the circle leads to the first step. */
function circle([page, name, left, top], i, report) {
  const value = report?.circles[page] ?? "", address = report ? `#${page}/${report.id}` : "#new";
  return `<a class="node caps" href="${address}" style="left:${left}%;top:${top}%;--i:${i}" data-circle="${page}">${disc(page)}${name}${value ? `<b class="${value.length > 8 ? "long" : ""}">${esc(value)}</b>` : ""}</a>`;
}

function reports(all, report) {
  return `<div class="frame list"><h2 class="caps">Your reports</h2><ul>${all.slice(0, SHOWN).map((one) => reportLine(one, one.id === report?.id)).join("")}</ul>
    ${all.length > SHOWN ? `<a class="all" href="#reports">All ${all.length} reports</a>` : ""}</div>`;
}

export function reportLine(one, isOpen = false) {
  const score = one.percent === null ? "–" : `${one.percent}%`;
  const state = one.is_running ? '<span class="spinner"></span>Being made' : "Not finished";
  return `<li><a href="#report/${one.id}" ${isOpen ? 'aria-current="true"' : ""}><span>${esc(one.job)}<small>${esc(one.market)} · ${one.level} · ${one.date}</small></span>${one.is_done ? `<b>${score}</b>` : `<span class="state">${state}</span>`}</a></li>`;
}

/** From today's score to the arrow of the logo. The stops stand on one curve that goes up. */
function way(report, roadmap) {
  const { stops } = roadmap;
  const place = (i) => {
    const right = (75.5 * i) / stops.length;
    return `left:${(8.5 + right).toFixed(1)}%;top:${(72 - 0.0771 * right ** 1.4926).toFixed(1)}%`;
  };
  const score = report.circles.report;
  return `<section class="way" aria-labelledby="way"><h2 class="serif" id="way">Your roadmap</h2><ol>
    <li class="stop now" style="${place(0)}"><a href="#report/${report.id}"><span class="disc serif ${score.length > 4 ? "long" : ""}"><b>${esc(score)}</b></span><span>Today<small>Match score</small></span></a></li>
    ${stops.map((stop, i) => `<li class="stop" style="${place(i + 1)}"><a href="#roadmap/${report.id}"><span class="disc serif"><b>${i + 1}</b></span><span>${esc(stop.name)}<small>${esc(stop.why)}</small></span></a></li>`).join("")}
  </ol><i class="tip"></i></section>`;
}
