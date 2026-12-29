// Colors and small helpers for drawing light. sky.js and flight.js draw with them.
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

export const GLOW = css("--glow"), HOT = css("--hot"), HAZE = css("--haze");
export const FULL = Math.PI * 2;
export const phone = matchMedia("(max-width: 720px)");
export const still = matchMedia("(prefers-reduced-motion: reduce)");

export const ink = (rgb, alpha) => `rgb(${rgb} / ${alpha})`;
export const mix = (a, b, t) => a + (b - a) * t;
export const sharpness = () => Math.min(devicePixelRatio || 1, 2);

/** Always the same "random" numbers, so the picture looks the same every time. */
export function dice(seed) {
  let number = seed;
  return () => (number = (number * 16807) % 2147483647) / 2147483647;
}

/** A small picture of a light. To copy it is much faster than to draw it again. */
function spark(rgb) {
  const picture = document.createElement("canvas"), pen = picture.getContext("2d");
  picture.width = picture.height = 64;
  const light = pen.createRadialGradient(32, 32, 0, 32, 32, 32);
  light.addColorStop(0, ink(HOT, 1));
  light.addColorStop(0.14, ink(HOT, 0.9));
  light.addColorStop(0.3, ink(rgb, 0.38));
  light.addColorStop(1, ink(rgb, 0));
  pen.fillStyle = light;
  pen.fillRect(0, 0, 64, 64);
  return picture;
}
const GOLD = spark(GLOW);
export const BLUE = spark(HAZE);

export function glow(pen, x, y, size, alpha = 1, look = GOLD) {
  if (alpha <= 0) return;
  pen.globalAlpha = Math.min(1, alpha);
  pen.drawImage(look, x - size, y - size, size * 2, size * 2);
  pen.globalAlpha = 1;
}

/** Draws the path that `make` describes. */
export function line(pen, color, width, make, dash = []) {
  pen.beginPath();
  make(pen);
  pen.setLineDash(dash);
  pen.strokeStyle = color;
  pen.lineWidth = width;
  pen.stroke();
  pen.setLineDash([]);
}
export const circle = (pen, x, y, r, color, width = 1, dash = [], from = 0, to = FULL) =>
  line(pen, color, width, () => pen.arc(x, y, r, from, to), dash);

/** A point on a Bézier curve. `t` goes from 0 to 1. */
export function onCurve([a, b, c, d], t) {
  const u = 1 - t;
  return [0, 1].map((k) => u ** 3 * a[k] + 3 * u * u * t * b[k] + 3 * u * t * t * c[k] + t ** 3 * d[k]);
}

/** Stars at fixed places: a share of the width and height, a size and a brightness. */
export function stars(count, seed) {
  const random = dice(seed);
  return Array.from({ length: count }, () => ({
    x: random(), y: random(), size: 0.8 + random() * 2.2, light: 0.1 + random() * 0.5, isGold: random() < 0.25,
    angle: random() * FULL, distance: random(), speed: 0.35 + random() * 0.9,
  }));
}
