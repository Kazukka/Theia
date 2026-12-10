/**
 * What colour is someone wearing? Ported from device/vision/appearance.py.
 * Names the main colour of a person's top (chest) and, when the whole body is
 * in view, their trousers. If no colour clearly dominates, says nothing
 * rather than guess. Never guesses who someone is, or their gender or age.
 */

const MIN_SHARE = 0.35;

/** OpenCV-style HSV: h 0-179, s and v 0-255. */
export function toHsv(r: number, g: number, b: number): [number, number, number] {
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  const v = max;
  const s = max === 0 ? 0 : ((max - min) * 255) / max;
  let h = 0;
  if (max !== min) {
    if (max === r) h = (60 * (g - b)) / (max - min);
    else if (max === g) h = 120 + (60 * (b - r)) / (max - min);
    else h = 240 + (60 * (r - g)) / (max - min);
    if (h < 0) h += 360;
  }
  return [Math.round(h / 2), Math.round(s), v];
}

export function colourName(h: number, s: number, v: number): string {
  if (v < 50) return "black";
  if (s < 40) return v > 190 ? "white" : "grey";
  if (h < 8 || h >= 170) return s < 120 && v > 170 ? "pink" : "red";
  if (h < 22) {
    if (v < 150) return "brown";
    return s < 110 ? "beige" : "orange";
  }
  if (h < 33) return "yellow";
  if (h < 85) return "green";
  if (h < 130) return "blue";
  if (h < 150) return "purple";
  return "pink";
}

interface Pixels {
  data: Uint8ClampedArray; // RGBA
  width: number;
  height: number;
}

/** The dominant colour in a region (pixels), sampled on a 24 x 24 grid. */
export function mainColour(
  img: Pixels,
  x1: number,
  y1: number,
  x2: number,
  y2: number,
): string | null {
  x1 = Math.max(0, Math.floor(x1));
  y1 = Math.max(0, Math.floor(y1));
  x2 = Math.min(img.width, Math.floor(x2));
  y2 = Math.min(img.height, Math.floor(y2));
  if (x2 <= x1 || y2 <= y1) return null;
  const counts = new Map<string, number>();
  const n = 24;
  for (let j = 0; j < n; j++) {
    const y = Math.floor(y1 + ((j + 0.5) * (y2 - y1)) / n);
    for (let i = 0; i < n; i++) {
      const x = Math.floor(x1 + ((i + 0.5) * (x2 - x1)) / n);
      const k = (y * img.width + x) * 4;
      const name = colourName(...toHsv(img.data[k]!, img.data[k + 1]!, img.data[k + 2]!));
      counts.set(name, (counts.get(name) ?? 0) + 1);
    }
  }
  let best: string | null = null;
  let most = 0;
  for (const [name, count] of counts) {
    if (count > most) [best, most] = [name, count];
  }
  return most / (n * n) >= MIN_SHARE ? best : null;
}

const a = (word: string) => ("aeiou".includes(word.charAt(0)) ? "an " : "a ") + word;

/** e.g. "in a red top and blue trousers", "in a red top", or null. Box in pixels. */
export function clothing(img: Pixels, box: [number, number, number, number]): string | null {
  const [x1, y1, x2, y2] = box;
  const w = x2 - x1;
  const h = y2 - y1;
  if (w < 20 || h < 40) return null;
  const top = mainColour(img, x1 + w * 0.3, y1 + h * 0.2, x1 + w * 0.7, y1 + h * 0.45);
  const bottom =
    h >= 1.8 * w ? mainColour(img, x1 + w * 0.3, y1 + h * 0.6, x1 + w * 0.7, y1 + h * 0.85) : null;
  if (top && bottom) return `in ${a(top)} top and ${bottom} trousers`;
  if (top) return `in ${a(top)} top`;
  return null;
}
