/// <reference lib="webworker" />
/**
 * vision.worker.ts — Theia's eyes, running in the visitor's browser.
 *
 * In a Web Worker so the page stays smooth. For every camera frame it runs:
 *   - the detector (YOLOE-26s with Theia's 160-thing vocabulary, exported by
 *     tools/web-demo/make_assets.py), then non-maximum suppression;
 *   - every few frames, Depth Anything V2 Small for how near things are
 *     (relative closeness 0..1, never metres);
 *   - clothing colours for people, and a brightness check (dark / covered).
 *
 * WebGPU when the browser has it, otherwise WebAssembly with a smaller image.
 * Frames are only looked at, never stored or sent anywhere.
 */

import * as ort from "onnxruntime-web/webgpu";
import { clothing } from "./appearance";
import {
  BLOCKED_SPREAD,
  CONFIDENCE_THRESHOLD,
  DARK_LEVEL,
  DEPTH_EVERY_CPU,
  DEPTH_EVERY_GPU,
  DEPTH_HEIGHT_CPU,
  DEPTH_HEIGHT_GPU,
  DEPTH_URL_CPU,
  DEPTH_URL_GPU,
  DETECT_SIZE_CPU,
  DETECT_SIZE_GPU,
  DETECTOR_URL,
  LABELS_URL,
  MAX_DETECTIONS,
  NMS_IOU,
  ORT_WASM_PATH,
} from "./config";
import { download } from "./download";
import type { Box, Detection } from "./scene";
import { PEOPLE } from "./vocabulary";

export type VisionRequest =
  { type: "load" } | { type: "frame"; bitmap: ImageBitmap; mirror: boolean };

export interface DepthPicture {
  width: number;
  height: number;
  closeness: Uint8Array; // 0 far .. 255 near
}

export type VisionReply =
  | { type: "progress"; file: "detector" | "depth"; loaded: number; total: number }
  | { type: "ready"; backend: "webgpu" | "wasm"; labels: string[] }
  | { type: "error"; message: string }
  | {
      type: "result";
      detections: Detection[];
      view: "ok" | "dark" | "blocked";
      depth: DepthPicture | null; // only on frames where depth ran
      ms: number;
    };

const post = (reply: VisionReply, transfer: Transferable[] = []) =>
  (self as DedicatedWorkerGlobalScope).postMessage(reply, transfer);

let detector: ort.InferenceSession | null = null;
let depthModel: ort.InferenceSession | null = null;
let labels: string[] = [];
let gpu = false;
let frameCount = 0;
let lastCloseness: { width: number; height: number; values: Float32Array } | null = null;

async function makeSession(buffer: ArrayBuffer): Promise<ort.InferenceSession> {
  const options = { graphOptimizationLevel: "all" as const };
  if (gpu) {
    try {
      return await ort.InferenceSession.create(new Uint8Array(buffer), {
        ...options,
        executionProviders: ["webgpu"],
      });
    } catch (error) {
      console.warn("WebGPU session failed, using WebAssembly:", error);
      gpu = false;
    }
  }
  return ort.InferenceSession.create(new Uint8Array(buffer), {
    ...options,
    executionProviders: ["wasm"],
  });
}

async function load(): Promise<void> {
  ort.env.wasm.wasmPaths = ORT_WASM_PATH;
  ort.env.wasm.numThreads = self.crossOriginIsolated
    ? Math.min(4, navigator.hardwareConcurrency || 1)
    : 1;
  const nav = navigator as Navigator & { gpu?: { requestAdapter(): Promise<unknown> } };
  gpu = Boolean(nav.gpu && (await nav.gpu.requestAdapter().catch(() => null)));

  labels = await (await fetch(LABELS_URL)).json();
  const [detectorFile, depthFile] = await Promise.all([
    download(DETECTOR_URL, (loaded, total) =>
      post({ type: "progress", file: "detector", loaded, total }),
    ),
    download(gpu ? DEPTH_URL_GPU : DEPTH_URL_CPU, (loaded, total) =>
      post({ type: "progress", file: "depth", loaded, total }),
    ),
  ]);
  detector = await makeSession(detectorFile);
  depthModel = await makeSession(depthFile);
  post({ type: "ready", backend: gpu ? "webgpu" : "wasm", labels });
}

// ---------------- One frame ----------------

function canvas(width: number, height: number) {
  const c = new OffscreenCanvas(width, height);
  const ctx = c.getContext("2d", { willReadFrequently: true });
  if (!ctx) throw new Error("No 2D canvas in this browser");
  return { c, ctx };
}

async function look(bitmap: ImageBitmap, mirror: boolean): Promise<void> {
  if (!detector || !depthModel) return;
  const started = performance.now();

  // The frame at the detector's working size, mirrored for a selfie camera
  // so "left" means the user's left.
  const size = gpu ? DETECT_SIZE_GPU : DETECT_SIZE_CPU;
  const scale = size / Math.max(bitmap.width, bitmap.height);
  const fw = Math.round(bitmap.width * scale);
  const fh = Math.round(bitmap.height * scale);
  const frame = canvas(fw, fh);
  if (mirror) frame.ctx.setTransform(-1, 0, 0, 1, fw, 0);
  frame.ctx.drawImage(bitmap, 0, 0, fw, fh);
  frame.ctx.setTransform(1, 0, 0, 1, 0, 0);
  bitmap.close();
  const pixels = frame.ctx.getImageData(0, 0, fw, fh);

  const view = checkView(pixels);
  const found = await detect(frame.c, fw, fh);

  // Depth every few frames; in between, the last closeness map is reused.
  let picture: DepthPicture | null = null;
  if (frameCount++ % (gpu ? DEPTH_EVERY_GPU : DEPTH_EVERY_CPU) === 0)
    picture = await depth(frame.c, fw, fh);

  const detections: Detection[] = found.map(({ label, confidence, box }) => ({
    label,
    confidence,
    box,
    closeness: lastCloseness ? boxCloseness(box) : null,
    appearance: PEOPLE.has(label)
      ? clothing(pixels, [box[0] * fw, box[1] * fh, box[2] * fw, box[3] * fh])
      : null,
  }));
  post(
    { type: "result", detections, view, depth: picture, ms: performance.now() - started },
    picture ? [picture.closeness.buffer] : [],
  );
}

/** "dark" if very dim, "blocked" if almost no detail (lens covered), else "ok". */
function checkView(img: ImageData): "ok" | "dark" | "blocked" {
  let sum = 0;
  let sumSq = 0;
  let n = 0;
  const step = Math.max(1, Math.floor(img.width / 160));
  for (let y = 0; y < img.height; y += step) {
    for (let x = 0; x < img.width; x += step) {
      const k = (y * img.width + x) * 4;
      const grey = 0.299 * img.data[k]! + 0.587 * img.data[k + 1]! + 0.114 * img.data[k + 2]!;
      sum += grey;
      sumSq += grey * grey;
      n++;
    }
  }
  const mean = sum / n;
  const spread = Math.sqrt(Math.max(0, sumSq / n - mean * mean));
  if (mean < DARK_LEVEL) return "dark";
  if (spread < BLOCKED_SPREAD) return "blocked";
  return "ok";
}

async function detect(source: OffscreenCanvas, fw: number, fh: number) {
  // Pad to multiples of 32 (the detector's stride) with YOLO's grey, centred.
  const iw = Math.ceil(fw / 32) * 32;
  const ih = Math.ceil(fh / 32) * 32;
  const px = Math.floor((iw - fw) / 2);
  const py = Math.floor((ih - fh) / 2);
  const input = canvas(iw, ih);
  input.ctx.fillStyle = "rgb(114,114,114)";
  input.ctx.fillRect(0, 0, iw, ih);
  input.ctx.drawImage(source, px, py);
  const rgba = input.ctx.getImageData(0, 0, iw, ih).data;
  const plane = iw * ih;
  const chw = new Float32Array(3 * plane);
  for (let i = 0; i < plane; i++) {
    chw[i] = rgba[i * 4]! / 255;
    chw[plane + i] = rgba[i * 4 + 1]! / 255;
    chw[2 * plane + i] = rgba[i * 4 + 2]! / 255;
  }
  const outputs = await detector!.run({ images: new ort.Tensor("float32", chw, [1, 3, ih, iw]) });
  const out = outputs[detector!.outputNames[0]!]!;
  const data = out.data as Float32Array;
  const anchors = out.dims[2]!;
  const classes = labels.length;

  const candidates: { label: number; confidence: number; box: Box }[] = [];
  for (let a = 0; a < anchors; a++) {
    let best = 0;
    let score = 0;
    for (let c = 0; c < classes; c++) {
      const s = data[(4 + c) * anchors + a]!;
      if (s > score) [best, score] = [c, s];
    }
    if (score < CONFIDENCE_THRESHOLD) continue;
    const cx = data[a]!;
    const cy = data[anchors + a]!;
    const w = data[2 * anchors + a]!;
    const h = data[3 * anchors + a]!;
    const clamp = (v: number) => Math.min(1, Math.max(0, v));
    candidates.push({
      label: best,
      confidence: score,
      box: [
        clamp((cx - w / 2 - px) / fw),
        clamp((cy - h / 2 - py) / fh),
        clamp((cx + w / 2 - px) / fw),
        clamp((cy + h / 2 - py) / fh),
      ],
    });
  }
  // Non-maximum suppression, per kind of thing.
  candidates.sort((a, b) => b.confidence - a.confidence);
  const kept: typeof candidates = [];
  for (const c of candidates) {
    if (kept.length >= MAX_DETECTIONS) break;
    if (kept.some((k) => k.label === c.label && overlap(k.box, c.box) > NMS_IOU)) continue;
    kept.push(c);
  }
  return kept.map((k) => ({
    label: labels[k.label] ?? "thing",
    confidence: k.confidence,
    box: k.box,
  }));
}

function overlap(a: Box, b: Box): number {
  const w = Math.min(a[2], b[2]) - Math.max(a[0], b[0]);
  const h = Math.min(a[3], b[3]) - Math.max(a[1], b[1]);
  if (w <= 0 || h <= 0) return 0;
  const inter = w * h;
  return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter);
}

const MEAN = [0.485, 0.456, 0.406];
const STD = [0.229, 0.224, 0.225];

async function depth(source: OffscreenCanvas, fw: number, fh: number): Promise<DepthPicture> {
  // About as many pixels as the desktop app's 252-high landscape image, both
  // sides multiples of 14 (the model's patch size).
  const base = gpu ? DEPTH_HEIGHT_GPU : DEPTH_HEIGHT_CPU;
  const s = Math.sqrt((base * base * 16) / 9 / (fw * fh));
  const dw = Math.max(14, Math.round((fw * s) / 14) * 14);
  const dh = Math.max(14, Math.round((fh * s) / 14) * 14);
  const small = canvas(dw, dh);
  small.ctx.drawImage(source, 0, 0, dw, dh);
  const rgba = small.ctx.getImageData(0, 0, dw, dh).data;
  const plane = dw * dh;
  const chw = new Float32Array(3 * plane);
  for (let i = 0; i < plane; i++) {
    for (let c = 0; c < 3; c++) chw[c * plane + i] = (rgba[i * 4 + c]! / 255 - MEAN[c]!) / STD[c]!;
  }
  const outputs = await depthModel!.run({
    pixel_values: new ort.Tensor("float32", chw, [1, 3, dh, dw]),
  });
  const out = outputs[depthModel!.outputNames[0]!]!;
  const raw = out.data as Float32Array; // inverse depth: bigger = nearer
  const [oh, ow] = [out.dims[1]!, out.dims[2]!];

  // Scale this frame to 0..1 with the 2nd and 98th percentiles, so a few odd
  // pixels don't stretch the scale.
  const sorted = Float32Array.from(raw).sort();
  const low = sorted[Math.floor(sorted.length * 0.02)]!;
  const high = sorted[Math.floor(sorted.length * 0.98)]!;
  const values = new Float32Array(raw.length);
  const bytes = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) {
    const v = Math.min(1, Math.max(0, (raw[i]! - low) / (high - low + 1e-6)));
    values[i] = v;
    bytes[i] = Math.round(v * 255);
  }
  lastCloseness = { width: ow, height: oh, values };
  return { width: ow, height: oh, closeness: bytes };
}

/** Median closeness in the middle half of the box (its edges are mostly background). */
function boxCloseness(box: Box): number {
  const map = lastCloseness!;
  const w = box[2] - box[0];
  const h = box[3] - box[1];
  const x1 = Math.floor((box[0] + w / 4) * map.width);
  const x2 = Math.max(x1 + 1, Math.ceil((box[2] - w / 4) * map.width));
  const y1 = Math.floor((box[1] + h / 4) * map.height);
  const y2 = Math.max(y1 + 1, Math.ceil((box[3] - h / 4) * map.height));
  const region: number[] = [];
  for (let y = y1; y < Math.min(y2, map.height); y++) {
    for (let x = x1; x < Math.min(x2, map.width); x++) region.push(map.values[y * map.width + x]!);
  }
  if (!region.length) return 0;
  region.sort((a, b) => a - b);
  return region[Math.floor(region.length / 2)]!;
}

self.onmessage = async (event: MessageEvent<VisionRequest>) => {
  const message = event.data;
  try {
    if (message.type === "load") await load();
    else if (message.type === "frame") await look(message.bitmap, message.mirror);
  } catch (error) {
    if (message.type === "frame") message.bitmap.close?.();
    post({ type: "error", message: error instanceof Error ? error.message : String(error) });
  }
};
