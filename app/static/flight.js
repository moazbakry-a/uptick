// The movement between the pages. Every page has the same ring of light.
// From the home page, the light of the brain runs to the clicked circle. The camera flies in, the
// circle becomes the ring, and all seven circles form the small menu at the top. On the way back,
// the same film plays backwards. Between two pages, the ring stays and only its number changes.
import { $, $$ } from "./parts.js";
import { BLUE, FULL, GLOW, HAZE, HOT, circle, glow, ink, line, mix, onCurve, sharpness, stars, still } from "./light.js";
import * as sky from "./sky.js";

// What happens when, in ms: start and end. In the last three lines, several things start one after
// the other: the start of the first one, and the time until the next one.
const FLIGHT = {
  end: 2200, light: [0, 300], wave: [290, 820], stars: [260, 1000], camera: [260, 900], fade: [400, 820],
  night: [400, 900], leave: [240, 340], move: [270, 900], icon: [620, 800], value: [740, 940], count: [820, 1500],
  large: [700, 1100], names: [820, 1100],
  texts: [820, 60],
  streams: [1000, 110],
  fills: [1360, 110],
};
const TURN = {
  end: 1300, light: [0, 280], wave: [240, 700], move: [0, 520], value: [60, 260], count: [100, 760],
  texts: [160, 40],
  streams: [280, 80],
  fills: [520, 80],
};
const TEXT = 380, STREAM = 420, FILL = 520; // how long one of these things takes
const BACK = 1.9; // the way back is faster

const home = $("#start"), inner = $("#inner"), view = $("#view"), menu = $("#orbit"), night = $("#night"), bar = $("#bar");
const canvas = $("#light"), pen = canvas.getContext("2d"), sky_ = stars(170, 7);

const trip = {
  plan: TURN, now: TURN.end, dir: 0, // the timeline. dir: 1 there, -1 back, 0 it has arrived
  isReady: true, // the new page is there. Until then, only the light runs
  from: null, light: null, // the circle that becomes the ring, and the place where the light starts
  circles: {}, // all circles on the home page
  ring: null, share: 0, number: 0, // what the ring shows now
  before: { share: 0, number: 0 }, // what it showed on the last page
  scroll: 0, // of the home page
  whenHome: null, // what to do after the way back
};
let page = null; // everything that moves on the open page
let isFirst = true; // the light of the home page goes on only once

const even = (t) => t;
const soft = (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2);
const out = (t) => 1 - (1 - t) ** 3;
const limit = (t) => Math.min(1, Math.max(0, t));
/** How far a part of the film is, from 0 to 1. A part that this film does not have is over. */
const part = (name, ease = out) => {
  const time = trip.plan[name];
  return time ? ease(limit((trip.now - time[0]) / (time[1] - time[0]))) : 1;
};
const oneOf = (name, i, length, ease = out) => {
  const [start, gap] = trip.plan[name], from = start + Math.min(i * gap, trip.plan.end - start - length);
  return ease(limit((trip.now - from) / length));
};
const middle = (element) => {
  const box = element.getBoundingClientRect();
  return { x: box.left + box.width / 2, y: box.top + box.height / 2, r: box.width / 2 };
};
const isOnScreen = ({ y }) => y > -20 && y < innerHeight + 20;
const isFlight = () => trip.plan === FLIGHT;

// ---- What the router calls ----

/** From the home page into a page. The light starts at once, also if the page is not ready yet. */
export function leave(start) {
  arriveNow();
  const heart = sky.heart(), from = start ? middle(start) : heart;
  Object.assign(trip, {
    plan: FLIGHT, now: 0, dir: 1, isReady: false, from, light: isOnScreen(heart) ? heart : null, circles: circlesAtHome(),
    share: 0, number: 0, before: { share: 0, number: 0 }, scroll: scrollY,
  });
  putBehind();
  page = null;
  view.replaceChildren();
  menu.hidden = true;
  inner.hidden = false;
  home.classList.remove("first");
  scrollTo(0, 0);
  size();
}

/** From one page to the next. `start` is the clicked circle in the menu. */
export function turn(start) {
  arriveNow();
  if (page && !still.matches) fadeOut();
  const { share, number, ring } = trip, from = page && ring;
  Object.assign(trip, { plan: TURN, now: 0, dir: 1, isReady: false, from, light: start ? middle(start) : null, before: { share, number } });
  home.hidden = true;
  inner.hidden = false;
}

/** The old content stays for a moment, so nothing disappears suddenly. */
function fadeOut() {
  const old = document.createElement("div");
  old.className = "old wrap";
  old.style.top = `${view.offsetTop - scrollY}px`;
  old.inert = true;
  old.append(...view.childNodes);
  for (const one of old.querySelectorAll("[id]")) one.removeAttribute("id");
  inner.append(old);
  old.animate({ opacity: [1, 0] }, 170).onfinish = () => old.remove();
}

/** The page has new content. After leave() and turn(), the film goes on. */
export function show() {
  const slot = $(".slot", view), value = slot && $(".value", slot);
  page = {
    slot, value, icon: slot && $(".icon", slot), text: value?.textContent ?? "",
    inside: slot ? [...slot.children].filter((one) => !one.matches(".icon")) : [],
    texts: $$("[data-in]", view), ends: $$("[data-light]", view), fills: $$("[data-fill]", view),
    small: menu.hidden ? [] : $$("a", menu).map((link) => ({ link, disc: $(".disc", link), to: null })),
  };
  for (const one of page.small) {
    one.disc.style.transform = "";
    one.to = middle(one.disc);
  }
  page.number = parseInt(page.text, 10) || 0;
  page.share = Number(slot?.dataset.share ?? 0);
  trip.isReady = true;
  size();
  if (still.matches) Object.assign(trip, { now: trip.plan.end, share: page.share, number: page.number });
  if (trip.dir > 0) move();
  if (still.matches && trip.dir > 0) arrive();
  paint(0);
}

/** Back home, into the circle of the page. */
export function back(name, whenHome) {
  if (isFlight() && trip.dir) return void Object.assign(trip, { dir: -1, whenHome }); // it turns round in the middle
  arriveNow();
  trip.whenHome = whenHome;
  home.hidden = false;
  const circle_ = () => $(`[data-circle="${name}"] .disc`) || $("#sky");
  putBehind();
  if (!isOnScreen(name ? middle(circle_()) : sky.heart())) {
    trip.scroll = 0;
    putBehind();
  }
  const heart = sky.heart(), end = $(`[data-circle="${name}"] .disc`);
  Object.assign(trip, {
    plan: FLIGHT, now: FLIGHT.end, dir: -1, from: end ? middle(end) : heart, light: isOnScreen(heart) ? heart : null,
    circles: circlesAtHome(), before: { share: 0, number: 0 },
  });
  aim();
  if (still.matches) land();
}

/** The home page without any film, for example after opening the app. */
export function showHome() {
  Object.assign(trip, { plan: FLIGHT, now: 0, dir: 0, ring: null });
  home.classList.toggle("first", isFirst);
  land();
}

/** A click does not wait for the end of the film. */
export function skip() {
  if (trip.dir > 0 && trip.isReady && trip.now > 400) trip.now = trip.plan.end - 1;
}

// ---- Places ----
function circlesAtHome() {
  home.style.transform = "none";
  return Object.fromEntries($$("[data-circle]", home).map((one) => [one.dataset.circle, middle($(".disc", one))]));
}
/** The home page stays where it is, but the other pages come in front of it. */
function putBehind() {
  home.classList.add("behind");
  home.style.top = `${-trip.scroll}px`;
  home.style.transform = "none";
  home.inert = true;
  aim();
}
function aim() {
  const box = home.getBoundingClientRect();
  if (trip.from) home.style.transformOrigin = `${trip.from.x - box.left}px ${trip.from.y - box.top}px`;
}
function size() {
  const sharp = sharpness(), top = $(".top", view), end = top ? top.getBoundingClientRect().bottom + scrollY + 60 : 0;
  const width = document.documentElement.clientWidth, height = Math.max(innerHeight, Math.min(end, 1800));
  canvas.style.height = `${height}px`;
  if (canvas.width === Math.round(width * sharp) && canvas.height === Math.round(height * sharp)) return;
  canvas.width = Math.round(width * sharp);
  canvas.height = Math.round(height * sharp);
}

// ---- The end of a film ----
function arriveNow() {
  if (!trip.dir) return;
  if (trip.dir < 0) return land();
  trip.now = trip.plan.end;
  move();
  arrive();
}
function arrive() {
  trip.dir = 0;
  if (page) Object.assign(trip, { share: page.share, number: page.number });
  home.hidden = true;
  home.classList.remove("behind");
  home.removeAttribute("style");
  bar.style.opacity = night.style.opacity = "";
  document.body.classList.remove("at-home");
  for (const one of page ? [...page.texts, ...page.fills, ...page.inside, page.icon, ...page.small.flatMap(({ link, disc }) => [link, disc])] : [])
    if (one) one.style.opacity = one.style.transform = "";
}
function land() {
  trip.now = trip.dir = 0;
  page = null;
  inner.hidden = true;
  view.replaceChildren();
  canvas.style.top = "";
  home.hidden = false;
  home.classList.remove("behind");
  home.removeAttribute("style");
  home.inert = false;
  for (const one of $$("[data-circle] .disc", home)) one.style.opacity = "";
  bar.style.opacity = "";
  night.style.opacity = 0;
  document.body.classList.add("at-home");
  scrollTo(0, trip.scroll);
  isFirst = false;
  trip.whenHome?.();
  trip.whenHome = null;
}

// ---- The film ----
let last = 0, painted = 0;
export function run(time) {
  const passed = Math.min(80, time - last); // after a pause, the film goes on where it was
  last = time;
  if (!home.hidden && (inner.hidden || trip.now < FLIGHT.camera[1])) sky.frame(time);
  if (!inner.hidden) {
    if (trip.dir) step(passed);
    if (!inner.hidden && (trip.dir || time - painted > 30)) { // a ring that rests needs only half of the pictures
      if (!trip.dir) rest(time - painted);
      painted = time;
      paint(time);
    }
  }
  requestAnimationFrame(run);
}
function step(passed) {
  const end = trip.isReady ? trip.plan.end : trip.plan.light[1] - 20;
  trip.now = Math.max(0, Math.min(end, trip.now + passed * trip.dir * (trip.dir < 0 ? BACK : 1)));
  move();
  if (trip.dir < 0 && !trip.now) land();
  else if (trip.dir > 0 && trip.now === trip.plan.end) arrive();
}
/** On an open page, the ring follows its value, for example the progress of a report. */
function rest(passed) {
  if (!page?.slot) return;
  const t = 1 - Math.exp(-passed / 160);
  page.share = Number(page.slot.dataset.share);
  trip.share += (page.share - trip.share) * t;
  if (!page.value || trip.number === page.number) return;
  const left = page.number - trip.number;
  trip.number = Math.abs(left) < 0.6 ? page.number : trip.number + left * t;
  write();
}
const write = () => { if (page.number) page.value.textContent = page.text.replace(/\d+/, Math.round(trip.number)); };

/** Moves the elements of both pages. The canvas follows in paint(). */
function move() {
  if (isFlight()) moveHome();
  if (!page) return;
  page.texts.forEach((one, i) => {
    const t = oneOf("texts", i, TEXT);
    if (one.className === "rule") return void (one.style.transform = `scaleX(${t})`); // the line grows
    one.style.opacity = t;
    one.style.transform = t < 1 ? `translateY(${(1 - t) * 16}px)` : "";
  });
  page.fills.forEach((one, i) => { one.style.transform = `scaleX(${oneOf("fills", i, FILL)})`; });
  if (!page.slot) return;
  placeRing();
  const count = part("count"), seen = part("value", even);
  trip.share = mix(trip.before.share, page.share, count);
  trip.number = mix(trip.before.number, page.number, count);
  if (page.value) write();
  const slot = middle(page.slot), { ring } = trip, way = `translate(${ring.x - slot.x}px, ${ring.y - slot.y}px)`;
  for (const one of page.inside) Object.assign(one.style, { opacity: seen, transform: way });
  page.icon.style.transform = `${way} scale(${ring.r / slot.r})`;
  page.icon.style.strokeWidth = isFlight() ? mix(1.4, 0.6, part("move", soft)) : "";
  page.icon.style.opacity = isFlight() ? part("leave", even) * (page.inside.length ? 1 - part("icon", even) : 1) : page.inside.length ? 0 : seen;
}
function moveHome() {
  const { now, circles } = trip, left = part("leave", even), go = part("move", soft);
  home.style.transform = `scale(${1 + part("camera", soft) * 2})`;
  home.style.opacity = 1 - part("fade", even);
  home.style.visibility = now >= FLIGHT.camera[1] ? "hidden" : "";
  night.style.opacity = part("night", even);
  bar.style.opacity = trip.scroll > 40 ? part("names", even) : "";
  const leaving = page?.small.length ? Object.keys(circles) : [];
  for (const one of $$("[data-circle]", home)) $(".disc", one).style.opacity = leaving.includes(one.dataset.circle) || isStart(circles[one.dataset.circle]) ? 1 - left : "";
  for (const { link, disc, to } of page?.small ?? []) {
    const from = circles[link.dataset.page], isOwn = link.ariaCurrent === "page" || !from;
    link.style.opacity = isOwn ? part("names", even) : left;
    disc.style.transform = isOwn ? "" : `translate(${(from.x - to.x) * (1 - go)}px, ${(from.y - to.y) * (1 - go)}px) scale(${mix(from.r / to.r, 1, go)})`;
  }
  menu.style.setProperty("--name", part("names", even));
}
const isStart = (place) => place && trip.from && Math.hypot(place.x - trip.from.x, place.y - trip.from.y) < 2;

function placeRing() {
  const slot = middle(page.slot), from = trip.from ?? { ...slot, r: slot.r * 0.8 };
  const go = part("move", soft), late = isFlight() ? out(go) : go;
  trip.ring = { x: mix(from.x, slot.x, go), y: mix(from.y, slot.y, late), r: mix(from.r, slot.r, go) };
}

// ---- The light ----
function paint(time) {
  // The canvas scrolls with the page. On the way back, it covers the screen again.
  canvas.style.top = isFlight() && trip.dir < 0 ? `${scrollY}px` : "";
  const box = canvas.getBoundingClientRect(), sharp = sharpness();
  if (box.bottom < 0) return;
  pen.setTransform(1, 0, 0, 1, 0, 0);
  pen.globalCompositeOperation = "source-over";
  pen.clearRect(0, 0, canvas.width, canvas.height);
  pen.setTransform(sharp, 0, 0, sharp, 0, -box.top * sharp); // now, all places are places on the screen
  pen.globalCompositeOperation = "lighter";
  pen.lineCap = "round";
  paintStars(box, time);
  if (isFlight() || trip.dir) paintLight();
  if (!page?.slot) return;
  if (!trip.dir) placeRing();
  const seen = isFlight() ? part("leave", even) : trip.from ? 1 : part("value", even);
  if (seen) paintRing(trip.ring, seen, time);
  page.ends.forEach((end, i) => paintStream(end, i, time));
}

function paintStars(box, time) {
  const seen = isFlight() ? part("night", even) : 1;
  if (seen) for (const star of sky_.slice(0, 60))
    glow(pen, star.x * box.width, box.top + star.y * innerHeight, star.size, seen * (0.15 + 0.5 * Math.sin(time / 1300 + star.angle * 9) ** 2), star.isGold ? undefined : BLUE);
  const fly = isFlight() ? part("stars", even) : 1;
  if (!fly || fly === 1) return;
  const { x, y } = trip.from, far = Math.hypot(innerWidth, innerHeight);
  for (const star of sky_) { // they fly past the camera
    const r = (star.distance * 0.5 + fly * fly * star.speed) * far, length = fly * (1 - fly) * star.speed * far * 0.38;
    const c = Math.cos(star.angle), s = Math.sin(star.angle);
    line(pen, ink(star.distance < 0.4 ? HOT : GLOW, Math.sin(Math.PI * fly) * 0.5), star.size * 0.6, () => {
      pen.moveTo(x + c * r, y + s * r);
      pen.lineTo(x + c * (r + length), y + s * (r + length));
    });
  }
}

/** The light runs to the circle, and a wave starts where it arrives. */
function paintLight() {
  const { light, now, plan } = trip, end = isFlight() ? trip.from : edge(trip.ring, light), run_ = part("light", (t) => t * t);
  if (!end) return;
  if (light && now < plan.light[1] + 120) {
    const fade = 1 - limit((now - plan.light[1]) / 120);
    if (isFlight()) glow(pen, light.x, light.y, 120, Math.sin(Math.PI * part("light", even)) * 0.9);
    for (let i = 0; i < 26; i++) {
      const t = run_ - i * 0.017;
      if (t > 0) glow(pen, mix(light.x, end.x, t), mix(light.y, end.y, t), 17 - i * 0.55, fade * (1 - i / 26));
    }
  }
  const wave = part("wave"), { x, y, r } = isFlight() ? trip.from : trip.ring, far = isFlight() ? Math.hypot(innerWidth, innerHeight) * 0.42 : r * 0.9;
  if (wave && wave < 1) for (const size_ of [1, 0.72]) circle(pen, x, y, r + wave * far * size_, ink(GLOW, 0.55 * (1 - wave)), 1.5);
}

/** The place on the ring that is the nearest to the light. */
function edge(ring, light) {
  if (!ring || !light) return ring;
  const away = Math.hypot(light.x - ring.x, light.y - ring.y) || 1;
  return { ...ring, x: ring.x + ((light.x - ring.x) / away) * ring.r, y: ring.y + ((light.y - ring.y) / away) * ring.r };
}

function paintRing({ x, y, r }, seen, time) {
  const large = part("large", even), share = trip.share, top = -FULL / 4, end = top + share * FULL;
  const halo = pen.createRadialGradient(x, y, 0, x, y, r * 1.5);
  halo.addColorStop(0, ink(GLOW, 0.2 * seen));
  halo.addColorStop(1, ink(GLOW, 0));
  pen.fillStyle = halo;
  pen.fillRect(x - r * 1.5, y - r * 1.5, r * 3, r * 3);

  circle(pen, x, y, r, ink(GLOW, 0.4 * seen));
  circle(pen, x, y, r * 0.83, ink(GLOW, 0.35 * seen), 1, [3, 6], time / 9000, time / 9000 + FULL);
  circle(pen, x, y, r * 1.24, ink(GLOW, 0.16 * large));
  circle(pen, x, y, r * 1.5, ink(HAZE, 0.4 * large), 1, [2, 8], -time / 14000, FULL - time / 14000);
  if (large) for (let i = 0; i < 100; i++) {
    const a = top + (i / 100) * FULL, isLit = i / 100 < share, to = r * (isLit ? 1.14 : 1.1);
    line(pen, ink(isLit ? HOT : GLOW, large * (isLit ? 0.75 : 0.25)), 1.2, () => {
      pen.moveTo(x + Math.cos(a) * r * 1.07, y + Math.sin(a) * r * 1.07);
      pen.lineTo(x + Math.cos(a) * to, y + Math.sin(a) * to);
    });
  }
  if (share < 0.004) return;
  for (const [width, light, color] of [[26, 0.07, GLOW], [14, 0.16, GLOW], [7, 0.6, GLOW], [2.6, 1, HOT]])
    circle(pen, x, y, r, ink(color, light * seen), width, [], top, end);
  for (let i = 0; i < 14; i++) {
    const a = top + ((time / 5200 + i / 14) % 1) * share * FULL;
    glow(pen, x + Math.cos(a) * r, y + Math.sin(a) * r, 6, 0.7 * seen);
  }
  if (share < 0.996) glow(pen, x + Math.cos(end) * r, y + Math.sin(end) * r, 24 + Math.sin(time / 500) * 4, seen);
}

/** The light flows from the ring to a row of the page. */
function paintStream(end, i, time) {
  const grow = oneOf("streams", i, STREAM, soft), to = end.getBoundingClientRect(), slot = page.slot.getBoundingClientRect();
  if (!grow || !to.height) return;
  const { x, y, r } = trip.ring, ex = to.left, ey = to.top + to.height / 2, isBeside = slot.right < ex;
  const a = isBeside ? (i - (page.ends.length - 1) / 2) * 0.3 : 2.4 + i * 0.17;
  const sx = x + Math.cos(a) * r * 1.24, sy = y + Math.sin(a) * r * 1.24;
  for (let j = 0; j < 7; j++) {
    const side = (j - 3) / 3, isMain = j === 3;
    const stream = isBeside
      ? [[sx, sy + side * 6], [mix(sx, ex, 0.5), sy + side * 15], [mix(sx, ex, 0.4), ey + side * 15], [ex, ey + side * 2]]
      : [[sx + side * 4, sy], [ex - 24 - i * 13 + side * 4, sy + 40], [ex - 30 - i * 10 + side * 4, ey - 26], [ex, ey + side * 2]];
    line(pen, ink(isMain ? HOT : GLOW, isMain ? 0.85 : 0.3), isMain ? 1.7 : 0.9, () => {
      for (let t = 0; t <= 24; t++) pen.lineTo(...onCurve(stream, (t / 24) * grow));
    }, j % 2 ? [] : [2, 6]);
    if (!isMain) continue;
    for (let k = 0; k < 5; k++) {
      const t = (time / 2300 + k / 5 + i * 0.13) % 1;
      if (t < grow) glow(pen, ...onCurve(stream, t), 6, Math.sin(Math.PI * t) * 0.9);
    }
    glow(pen, ...onCurve(stream, grow), grow < 1 ? 20 : 11, 0.9);
  }
}

/** The stars behind the pages. They do not move, so they are drawn only once. */
export function drawNight() {
  const sharp = sharpness(), top = night.getContext("2d");
  night.width = innerWidth * sharp;
  night.height = innerHeight * sharp;
  top.scale(sharp, sharp);
  top.globalCompositeOperation = "lighter";
  for (const star of stars(Math.round((innerWidth * innerHeight) / 6500), 5))
    glow(top, star.x * innerWidth, star.y * innerHeight, star.size, star.light * 0.8, star.isGold ? undefined : BLUE);
  if (!inner.hidden) {
    size();
    paint(0);
  }
}
