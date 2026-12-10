/// <reference lib="webworker" />
/**
 * ears.worker.ts — push-to-talk speech recognition in the browser with
 * Whisper (transformers.js). Whisper base on devices with WebGPU (usually
 * laptops and desktops, which are fast enough), Whisper tiny elsewhere.
 * English only: the browser voice speaks English.
 *
 * Audio arrives as 16 kHz samples after the talk button is released; it is
 * transcribed and then dropped, never stored or sent anywhere.
 */

import { EARS_MODEL_CPU, EARS_MODEL_GPU, ORT_WASM_PATH } from "./config";

export type EarsRequest = { type: "load" } | { type: "hear"; id: number; samples: Float32Array };
export type EarsReply =
  | { type: "progress"; loaded: number; total: number }
  | { type: "ready"; model: string }
  | { type: "heard"; id: number; text: string }
  | { type: "error"; id?: number | undefined; message: string };

const post = (reply: EarsReply) => (self as DedicatedWorkerGlobalScope).postMessage(reply);

type Transcriber = (audio: Float32Array) => Promise<{ text: string } | { text: string }[]>;
let transcribe: Transcriber | null = null;
const files = new Map<string, [number, number]>();

async function load() {
  const { env, pipeline } = await import("@huggingface/transformers");
  if (env.backends.onnx.wasm) {
    env.backends.onnx.wasm.wasmPaths = ORT_WASM_PATH;
    env.backends.onnx.wasm.numThreads = self.crossOriginIsolated
      ? Math.min(4, navigator.hardwareConcurrency || 1)
      : 1;
  }
  const nav = navigator as Navigator & { gpu?: { requestAdapter(): Promise<unknown> } };
  const strong = Boolean(nav.gpu && (await nav.gpu.requestAdapter().catch(() => null)));
  const model = strong ? EARS_MODEL_GPU : EARS_MODEL_CPU;
  transcribe = (await pipeline("automatic-speech-recognition", model, {
    dtype: "q8",
    device: "wasm",
    progress_callback: (p: { status: string; file?: string; loaded?: number; total?: number }) => {
      if (p.status !== "progress" || !p.file) return;
      files.set(p.file, [p.loaded ?? 0, p.total ?? 0]);
      let loaded = 0;
      let total = 0;
      for (const [l, t] of files.values()) {
        loaded += l;
        total += t;
      }
      post({ type: "progress", loaded, total });
    },
  })) as unknown as Transcriber;
  post({ type: "ready", model });
}

self.onmessage = async (event: MessageEvent<EarsRequest>) => {
  const message = event.data;
  try {
    if (message.type === "load") {
      await load();
    } else if (message.type === "hear" && transcribe) {
      const result = await transcribe(message.samples);
      const text = (
        Array.isArray(result) ? result.map((r) => r.text).join(" ") : result.text
      ).trim();
      // Whisper writes sounds it can't make out as "[BLANK_AUDIO]", "(music)" and so on.
      const words = text.replace(/\[[^\]]*\]|\([^)]*\)/g, "").trim();
      post({ type: "heard", id: message.id, text: words });
    }
  } catch (error) {
    post({
      type: "error",
      id: message.type === "hear" ? message.id : undefined,
      message: error instanceof Error ? error.message : String(error),
    });
  }
};
