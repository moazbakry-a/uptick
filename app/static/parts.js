// Small parts that every page uses.
// Texts from ads, the CV and the AI are never trusted: every one goes through esc().
export const $ = (selector, root = document) => root.querySelector(selector);
export const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
export const esc = (text) => String(text ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
export const IS_DEMO = new URLSearchParams(location.search).get("demo") === "1";

const ICONS = {
  // The seven circles. Their names are also the names of the pages.
  report: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10M12 11.5a.5.5 0 1 0 0 1 .5.5 0 0 0 0-1",
  ads: "M5 4h14v16H5zM8 8h8M8 12h8M8 16h5",
  skills: "M4 6h15M4 12h10M4 18h6",
  nice: "m12 4 2.4 5.2 5.6.7-4.1 3.9 1.1 5.6L12 16.6 7 19.4l1.1-5.6L4 9.9l5.6-.7z",
  insights: "M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.7.6 1 1.3 1 2.1h5c0-.8.3-1.5 1-2.1A6 6 0 0 0 12 3z",
  roadmap: "M5 21V4h13l-3 4.5 3 4.5H5",
  next: "M4 20h4v-5h4v-5h4V5h4",
  // The five steps
  check: "M6 3h8l4 4v14H6zM14 3v4h4M12 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4M8.5 18c.4-2 1.8-3 3.5-3s3.1 1 3.5 3",
  collect: "M3 5h18l-7 8v5l-4 2v-7z",
  analyze: "M12 5a3 3 0 0 0-5.6 1A3.3 3.3 0 0 0 4 9.5 3.5 3.5 0 0 0 4.5 14 3.3 3.3 0 0 0 7.5 18 2.8 2.8 0 0 0 12 18.5zM12 5a3 3 0 0 1 5.6 1A3.3 3.3 0 0 1 20 9.5a3.5 3.5 0 0 1-.5 4.5 3.3 3.3 0 0 1-3 4 2.8 2.8 0 0 1-4.5.5M8 10c1.5 0 2 .8 2 2M16 10c-1.5 0-2 .8-2 2M8 15.5c.6-.8 1.2-1 2-1M16 15.5c-.6-.8-1.2-1-2-1",
  match: "M4 20v-5M9 20v-8M14 20v-6M19 20V9M4 10l5-4 4 3 7-6M16 3h4v4",
  learn: "M9 15c0-5 3-10 11-11 0 8-5 11.5-10.5 11.5zM9 15l-2.5-.5 2-4.5 2.5-.5M9.5 15.5l.5 2.5 4.5-2 .5-3M6 17c-1.5.5-2 3-2 3s2.5-.5 3-2M15.2 7.3a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3",
  // The other pages and the buttons
  plus: "M12 5v14M5 12h14",
  reports: "M7 4h13v13H7zM4 8v12h12M11 9h5M11 13h3",
  model: "M4 8h9M17 8h3M4 16h3M11 16h9M15 6v4M9 14v4",
  upload: "M12 16V4M7 9l5-5 5 5M4 20h16",
  down: "M12 4v12M7 11l5 5 5-5M4 20h16",
  done: "M5 12l5 5 9-10",
  close: "M6 6l12 12M18 6 6 18",
  warn: "M12 4 2.5 20h19zM12 10v4M12 17v.1",
  info: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M12 11v5M12 8v.1",
};
export const icon = (name) => `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICONS[name]}"/></svg>`;
export const disc = (name) => `<span class="disc">${icon(name)}</span>`;

/** The circles around the brain: page, name, and place in percent of the stage. */
export const CIRCLES = [
  ["report", "Match score", 50, 7],
  ["ads", "Job ads", 19, 16],
  ["skills", "Skills", 9, 44],
  ["nice", "Nice to have", 17, 73],
  ["insights", "Insights", 81, 16],
  ["roadmap", "Learn first", 91, 44],
  ["next", "Next level", 83, 73],
];

export const note = (text, button = "", role = "note") =>
  `<div class="note" role="${role}">${icon("warn")}<span>${text}</span>${button}</div>`;
export const footer = () =>
  `<footer>${IS_DEMO ? "Demo: the CV, the ads and the AI answers are invented" : "Your reports stay on your computer"}</footer>`;

let toastTimer;
export function toast(text) {
  const box = $("#toast");
  box.textContent = text;
  box.classList.add("on");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => box.classList.remove("on"), 2600);
}
