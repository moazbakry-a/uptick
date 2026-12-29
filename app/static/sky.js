// The picture behind the home page: a brain of light with lines to its seven circles, a beam that
// falls down to the five steps, and the way of the roadmap.
// The still picture is drawn only once. After that, only the sparks and the way move.
import { $, $$ } from "./parts.js";
import { BLUE, FULL, GLOW, HAZE, HOT, circle, dice, glow, ink, line, onCurve, phone, sharpness, stars, still } from "./light.js";

// The outline of the brain and its folds, in a field of 400 x 340.
const CORTEX = "M22 150C12 92 58 32 130 14C204-5 292 4 342 50C388 92 394 150 373 190C362 212 342 222 318 217C292 224 264 224 246 232C222 252 180 264 140 257C108 252 90 232 95 208C62 208 30 190 22 150Z";
const CEREBELLUM = "M252 238C282 224 332 222 346 238C352 268 320 292 286 286C264 282 247 262 252 238Z";
const STEM = "M212 248C224 274 238 304 258 336L276 329C266 300 257 270 249 246Z";
const FOLDS = [
  "M95 208C130 190 190 178 268 158C290 150 306 138 316 120", "M198 5C186 48 190 92 162 142",
  "M264 8C258 52 292 84 336 104", "M112 22C116 62 84 96 38 112", "M108 236C160 230 214 210 300 204",
  "M236 26C222 74 238 116 214 168", "M60 60C92 76 112 108 104 150C100 168 84 180 62 184",
  "M150 18C142 60 150 96 128 130", "M300 30C310 70 350 100 384 140", "M262 254C290 246 320 246 344 250",
  "M258 268C286 262 314 264 336 268",
];
const REACH = 40; // the longest thread between two points

let random = dice(11);
const brain = grow();

/** Points on the outline, on the folds and inside. Each is joined with its nearest neighbours. */
function grow() {
  const points = [], threads = [];
  const along = (outline, gap, power) => {
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", outline);
    for (let at = 0, end = path.getTotalLength(); at < end; at += gap * (0.7 + random() * 0.6)) {
      const { x, y } = path.getPointAtLength(at);
      points.push({ x: x + random() * 3 - 1.5, y: y + random() * 3 - 1.5, power: power * (0.6 + random() * 0.7) });
    }
  };
  along(CORTEX, 7, 1);
  along(CEREBELLUM, 6, 0.9);
  along(STEM, 9, 0.8);
  for (const fold of FOLDS) along(fold, 9, 0.75);

  const pen = document.createElement("canvas").getContext("2d");
  const shapes = [CORTEX, CEREBELLUM, STEM].map((outline) => new Path2D(outline));
  const distance = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
  for (let tries = 0, inside = 0; tries < 4000 && inside < 260; tries++) {
    const point = { x: random() * 400, y: random() * 340 };
    if (!shapes.some((shape) => pen.isPointInPath(shape, point.x, point.y))) continue;
    if (points.some((other) => distance(point, other) <= 9)) continue;
    points.push({ ...point, power: random() ** 3 });
    inside++;
  }
  points.forEach((a, i) => {
    const near = points.map((b, j) => ({ b, j, far: distance(a, b) })).filter(({ j, far }) => j !== i && far < REACH);
    near.sort((one, two) => one.far - two.far);
    for (const { b, j, far } of near.slice(0, 5)) if (i < j || random() < 0.15) threads.push({ a, b, far });
  });
  return { points, threads };
}

// ---- The still picture ----
const picture = document.createElement("canvas"), pen = picture.getContext("2d");
let canvas, top, view = null, streams = [], sparks = [];

/** Measures the page and draws everything that does not move. */
export function build() {
  random = dice(29);
  canvas = $("#sky");
  top = canvas.getContext("2d");
  const box = canvas.getBoundingClientRect(), sharp = sharpness();
  for (const one of [canvas, picture]) {
    one.width = box.width * sharp;
    one.height = box.height * sharp;
  }
  pen.scale(sharp, sharp);
  pen.globalCompositeOperation = "lighter";
  const at = (element, right = 0.5, down = 0.5) => {
    const r = element.getBoundingClientRect();
    return { x: r.left - box.left + r.width * right, y: r.top - box.top + r.height * down, width: r.width, height: r.height };
  };
  const stage = at($("#stage"), 0.5, 0.47), size = Math.min(stage.width * 0.5, stage.height * 0.66, 390);
  view = {
    width: box.width, height: box.height, sharp, size, x: stage.x, y: stage.y, zoom: size / 400,
    ground: at($("#stage"), 0.5, 1).y + (phone.matches ? 6 : 26), // where the beam meets the water
    circles: $$("[data-circle] .disc").map((one) => at(one)), stage,
    label: at($("[data-circle]"), 0.5, 1).y, steps: $$("#steps .disc").map((one) => at(one, phone.matches ? 0 : 0.5, phone.matches ? 0.5 : 0)),
  };
  drawStars();
  drawHorizon();
  drawOrbits();
  drawLines();
  drawBrain();
  drawBeam();
  drawStreams();
  layWay(at);
  frame(0);
}

function drawStars() {
  const { width, height } = view;
  for (const star of stars(Math.round((width * height) / 5200), 29))
    glow(pen, star.x * width, star.y * height, star.size, star.light, star.isGold ? undefined : BLUE);
}

/** Blue lines like water in the night. */
function drawHorizon() {
  const { width, x: middle, ground } = view;
  for (let i = 0; i < 30; i++) {
    line(pen, ink(HAZE, 0.3 * (1 - i / 32)), 0.8, () => {
      for (let x = 0; x <= width; x += 14) {
        const far = Math.abs(x - middle) / width;
        const waves = Math.sin(x / 120 + i * 0.5) * 18 + Math.sin(x / 41 + i) * 4;
        pen.lineTo(x, ground - 34 + i * 7 + waves * far - far * far * 60);
      }
    });
  }
}

function drawOrbits() {
  const { x, y, stage } = view, r = Math.min(stage.width * 0.41, stage.height * 0.47);
  circle(pen, x, y, r, ink(GLOW, 0.42), 0.9);
  circle(pen, x, y, r * 1.04, ink(GLOW, 0.2), 0.9, [2, 7]);
  circle(pen, x, y, r * 0.8, ink(GLOW, 0.28), 0.9);
  circle(pen, x, y, r * 0.72, ink(HAZE, 0.18), 0.9, [2, 7]);
  circle(pen, x, y, r * 1.25, ink(HAZE, 0.21), 0.9);
  for (let i = 0; i < 120; i++) {
    const a = (i / 120) * FULL, from = r * 0.8, to = from + (i % 10 ? 3 : 8);
    line(pen, ink(GLOW, 0.28), 0.9, () => {
      pen.moveTo(x + Math.cos(a) * from, y + Math.sin(a) * from);
      pen.lineTo(x + Math.cos(a) * to, y + Math.sin(a) * to);
    });
  }
}

/** From the brain to the seven circles. */
function drawLines() {
  const { x, y, size, label } = view;
  view.lines = view.circles.map((end) => {
    const a = Math.atan2(end.y - y, end.x - x), isAbove = Math.abs(end.x - x) < 5, r = end.width / 2 + 8;
    const from = [x + Math.cos(a) * size * 0.36, y + Math.sin(a) * size * 0.3];
    return [from, isAbove ? [x, label + 7] : [end.x - Math.cos(a) * r, end.y - Math.sin(a) * r]];
  });
  for (const [from, to] of view.lines) {
    const light = pen.createLinearGradient(...from, ...to);
    light.addColorStop(0, ink(GLOW, 0.1));
    light.addColorStop(1, ink(GLOW, 0.6));
    line(pen, light, 1, () => { pen.moveTo(...from); pen.lineTo(...to); });
    glow(pen, ...to, 6, 0.9);
  }
}

const inBrain = ({ x, y }) => [view.x + (x - 200) * view.zoom, view.y + (y - 150) * view.zoom];

function drawBrain() {
  const { x, y, size, zoom } = view;
  const halo = pen.createRadialGradient(x, y, 0, x, y, size * 0.75);
  halo.addColorStop(0, ink(GLOW, 0.34));
  halo.addColorStop(0.35, ink(GLOW, 0.11));
  halo.addColorStop(1, ink(GLOW, 0));
  pen.fillStyle = halo;
  pen.fillRect(x - size, y - size, size * 2, size * 2);

  for (const { a, b, far } of brain.threads) {
    const light = 0.16 + 0.5 * (1 - far / REACH) * (0.4 + (a.power + b.power) / 2);
    line(pen, ink(GLOW, light), 0.75, () => { pen.moveTo(...inBrain(a)); pen.lineTo(...inBrain(b)); });
  }
  pen.save();
  pen.lineJoin = "round";
  pen.translate(x - 200 * zoom, y - 150 * zoom);
  pen.scale(zoom, zoom);
  const outlines = [[CORTEX, 0.22, 5], [CORTEX, 0.75, 1.1], [CEREBELLUM, 0.6, 1], [STEM, 0.5, 1], ...FOLDS.map((fold) => [fold, 0.42, 1])];
  for (const [outline, light, width] of outlines) {
    pen.strokeStyle = ink(GLOW, light);
    pen.lineWidth = width;
    pen.stroke(new Path2D(outline));
  }
  pen.restore();
  for (const point of brain.points) glow(pen, ...inBrain(point), 1.6 + point.power * 4.6 * Math.max(zoom, 0.6), 0.45 + point.power * 0.6);
  for (let i = 0; i < 26; i++) {
    const end = inBrain(brain.points[Math.floor(random() * brain.points.length)]), ray = pen.createLinearGradient(x, y, ...end);
    ray.addColorStop(0, ink(HOT, 0.55));
    ray.addColorStop(1, ink(GLOW, 0));
    line(pen, ray, 0.9, () => { pen.moveTo(x, y); pen.lineTo(...end); });
  }
}

/** The light that falls from the brain, and the rings where it meets the water. */
function drawBeam() {
  const { x, y, ground, size } = view;
  for (const [width, light] of [[92, 0.07], [52, 0.1], [24, 0.22], [9, 0.55], [3, 1]]) {
    const beam = pen.createLinearGradient(x - width / 2, 0, x + width / 2, 0);
    beam.addColorStop(0, ink(GLOW, 0));
    beam.addColorStop(0.5, ink(width < 10 ? HOT : GLOW, light));
    beam.addColorStop(1, ink(GLOW, 0));
    pen.fillStyle = beam;
    pen.fillRect(x - width / 2, y, width, ground - y);
  }
  for (let i = 0; i < 16; i++) {
    const side = (random() - 0.5) * 78;
    line(pen, ink(GLOW, 0.5), 1, () => { pen.moveTo(x + side * 0.3, y + 40); pen.lineTo(x + side, ground); }, [1, 3 + random() * 9]);
  }
  for (let i = 1; i < 17; i++) {
    const r = i * i * 1.05 * (phone.matches ? 0.55 : 1) + 8;
    line(pen, ink(GLOW, 0.75 * (1 - i / 18)), 1, () => pen.ellipse(x, ground, r, r * 0.17, 0, 0, FULL), i % 3 ? [] : [2, 4]);
  }
  glow(pen, x, y, size * 0.2, 0.95);
  glow(pen, x, y, size * 0.08);
  glow(pen, x, ground, 74, 0.9);
  glow(pen, x, ground, 28);
}

/** From the water to the five steps. The curves are kept for the sparks. */
function drawStreams() {
  const { x, ground, steps } = view, narrow = phone.matches;
  streams = [];
  steps.forEach((end, number) => {
    const height = end.y - ground;
    for (let i = 0; i < 17; i += narrow ? 4 : 1) {
      const side = i / 16 - 0.5, isMiddle = i === 8, spread = isMiddle ? 0 : 1;
      const stream = narrow
        ? [[x + side * 24, ground], [x + side * 60, ground + 70], [end.x - 26 - number * 2 + side * 14, ground + 30], [end.x, end.y + side * 10]]
        : [
            [x + side * 34, ground + Math.abs(side) * 4],
            [x + (end.x - x) * 0.1 + side * 70, ground + height * 0.62],
            [end.x + side * 104, ground + height * 0.3],
            [end.x + side * 62 * spread, end.y - spread * (Math.abs(side) * 26 + random() * 14)],
          ];
      const draw = () => { pen.moveTo(...stream[0]); pen.bezierCurveTo(...stream[1], ...stream[2], ...stream[3]); };
      const light = isMiddle ? ink(HOT, 0.9) : ink(GLOW, 0.16 + 0.3 * (1 - Math.abs(side) * 2));
      line(pen, light, isMiddle ? 1.9 : 0.9, draw, i % 2 ? [1.5, 4 + random() * 5] : []);
      if (isMiddle) line(pen, ink(GLOW, narrow ? 0.07 : 0.2), 9, draw);
      streams.push(stream);
    }
    glow(pen, end.x, end.y, narrow ? 13 : 24);
  });
  sparks = Array.from({ length: 150 }, (_, i) => ({
    at: random(), speed: 0.0011 + random() * 0.002, stream: Math.floor(random() * streams.length), isBeam: i % 4 === 0, side: random() - 0.5,
  }));
}

// ---- What moves ----
export function frame(time) {
  if (!view) return;
  const { width, height, sharp, x, y, ground } = view;
  // Only the part that one can see is drawn again.
  const box = canvas.getBoundingClientRect(), from = Math.max(0, Math.floor(-box.top / (box.height / height)) - 2);
  const part = Math.min(height - from, innerHeight + 4);
  if (part <= 0) return;
  top.setTransform(1, 0, 0, 1, 0, 0);
  top.globalCompositeOperation = "source-over";
  top.clearRect(0, from * sharp, width * sharp, part * sharp);
  top.drawImage(picture, 0, from * sharp, width * sharp, part * sharp, 0, from * sharp, width * sharp, part * sharp);
  top.scale(sharp, sharp);
  top.globalCompositeOperation = "lighter";

  for (const spark of sparks) {
    if (time) spark.at = (spark.at + spark.speed * (spark.isBeam ? 2 : 1)) % 1;
    const point = spark.isBeam ? [x + spark.side * 46, y + (ground - y) * spark.at] : onCurve(streams[spark.stream], spark.at);
    glow(top, ...point, 4.5, Math.sin(Math.PI * spark.at) * (phone.matches && !spark.isBeam ? 0.5 : 0.95));
  }
  for (let i = 0; i < 34; i++) glow(top, ...inBrain(brain.points[(i * 37) % brain.points.length]), 9, Math.sin(time / 900 + i * 1.7) * 0.8);
  glow(top, x, y, 46 + Math.sin(time / 1100) * 8, 0.5);
  lightLine(time);
  drawWay(time);
}

/** Sparks run to the circle under the mouse: this is where a click would go. */
function lightLine(time) {
  const number = $$("[data-circle]").findIndex((one) => one.matches(":hover, :focus-visible"));
  if (number < 0 || !time) return;
  const [from, to] = view.lines[number];
  for (let i = 0; i < 7; i++) {
    const t = (time / 900 + i / 7) % 1;
    glow(top, from[0] + (to[0] - from[0]) * t, from[1] + (to[1] - from[1]) * t, 8, Math.sin(Math.PI * t));
  }
}

/** The middle of the brain on the screen. */
export function heart() {
  const box = canvas.getBoundingClientRect();
  return { x: box.left + view.x, y: box.top + view.y, r: 34 };
}

// ---- The way of the roadmap: the light climbs from today's score to the arrow of the logo ----
const CLIMB = 2200, PIECES = 30; // ms, and points between two stops
let way = [], isUp = true, climb = 0, climbFrom = 0;

/** A smooth line through the middle of all stops. */
function layWay(at) {
  way = [];
  const stops = $$(".stop .disc").map((one) => at(one));
  if (!stops.length) return;
  isUp = !phone.matches;
  const knots = isUp ? [...stops, at($(".tip"))] : stops;
  knots.slice(0, -1).forEach((b, i) => {
    const a = knots[i - 1] || b, c = knots[i + 1], d = knots[i + 2] || c;
    const piece = [[b.x, b.y], [b.x + (c.x - a.x) / 6, b.y + (c.y - a.y) / 6], [c.x - (d.x - b.x) / 6, c.y - (d.y - b.y) / 6], [c.x, c.y]];
    for (let t = 0; t < PIECES; t++) way.push(onCurve(piece, t / PIECES));
  });
  way.push([knots.at(-1).x, knots.at(-1).y]);
  if (still.matches) climb = 1;
}

function drawWay(time) {
  if (!way.length) return;
  const last = way.length - 1;
  if (climb < 1 && time && $(".way").getBoundingClientRect().top < innerHeight * 0.62) {
    climbFrom ||= time;
    climb = Math.min(1, (time - climbFrom) / CLIMB);
  }
  const now = (climb < 0.5 ? 2 * climb * climb : 1 - (2 - 2 * climb) ** 2 / 2) * last;
  $$(".stop").forEach((stop, i) => stop.classList.toggle("lit", climb > 0 && now >= i * PIECES - 2));
  top.lineJoin = top.lineCap = "round";
  trail(last, 0, ink(GLOW, 0.2), 1, [2, 7]);
  if (!climb) return;
  for (const side of isUp ? [-15, -10, -5, 5, 10, 15] : [-5, 5]) trail(now, side, ink(GLOW, 0.3), 0.9, side % 10 ? [2, 6] : []);
  trail(now, 0, ink(GLOW, 0.1), 13);
  trail(now, 0, ink(GLOW, 0.4), 5);
  trail(now, 0, ink(HOT, 0.95), 1.9);
  for (let i = 0; i < 16; i++) {
    const spark = ((time / 9000 + i / 16) % 1) * last;
    if (spark < now) glow(top, ...onWay(spark), 7, 0.85);
  }
  if (climb < 1) glow(top, ...onWay(now), 30);
  else if (isUp) drawArrow(time);
}

function onWay(place) {
  const i = Math.min(way.length - 1, Math.floor(place)), next = way[Math.min(way.length - 1, i + 1)], t = place - i;
  return [way[i][0] + (next[0] - way[i][0]) * t, way[i][1] + (next[1] - way[i][1]) * t];
}

/** The way until `end`. `side` moves the line a little to the left or right. */
function trail(end, side, color, width, dash) {
  const last = way.length - 1;
  line(top, color, width, () => {
    for (let i = 0; i <= end; i++) {
      const [x, y] = way[i], next = way[Math.min(last, i + 1)], before = way[Math.max(0, i - 1)];
      const [u, v] = [next[0] - before[0], next[1] - before[1]], length = Math.hypot(u, v) || 1;
      const off = side * Math.sin((Math.PI * i) / last) * (1 + 0.5 * Math.sin(i / 11 + side));
      top.lineTo(x - (v / length) * off, y + (u / length) * off);
    }
    if (end < last && !side) top.lineTo(...onWay(end));
  }, dash);
}

function drawArrow(time) {
  const [x, y] = way.at(-1), [u, v] = way.at(-7), a = Math.atan2(y - v, x - u), size = 25;
  for (const [color, width] of [[ink(GLOW, 0.16), 15], [ink(GLOW, 0.6), 7], [ink(HOT, 1), 3]])
    line(top, color, width, () => {
      top.moveTo(x - Math.cos(a - 0.62) * size, y - Math.sin(a - 0.62) * size);
      top.lineTo(x, y);
      top.lineTo(x - Math.cos(a + 0.62) * size, y - Math.sin(a + 0.62) * size);
    });
  glow(top, x, y, 30 + Math.sin(time / 600) * 6, 0.75);
}

/** After a new report or roadmap, the light climbs again. */
export function resetWay() {
  climb = climbFrom = 0;
}
