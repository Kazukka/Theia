/// <reference lib="webworker" />
/**
 * voice.worker.ts — Theia's voice in the browser, in a worker so speaking
 * never makes the page or the camera stutter. Two voices, the same two the
 * desktop app has:
 *
 *   "piper"  — Piper (en_US hfc_female). About ten times lighter than Kokoro,
 *              so a sentence is ready in about a second even without a
 *              graphics card. The default.
 *   "kokoro" — Kokoro-82M ("af_heart"), the most natural voice, through
 *              kokoro-js. In a browser it needs a few seconds per sentence on
 *              a typical laptop, so it is an option for powerful computers.
 *
 * Both turn text into speech sounds with eSpeak NG (the "phonemizer"
 * package). Warnings and greetings don't come here: they are pre-recorded
 * clips that play at once (see speaker.ts).
 */

// The same onnxruntime-web build as vision.worker.ts (its files are the ones
// on ORT_WASM_PATH); Piper runs on its WebAssembly backend.
import * as ort from "onnxruntime-web/webgpu";
import { phonemize } from "phonemizer";
import {
  ORT_WASM_PATH,
  PIPER_CONFIG_URL,
  PIPER_MODEL_URL,
  VOICE_MODEL,
  VOICE_NAME,
  type VoiceEngine,
} from "./config";
import { download } from "./download";

export type VoiceRequest =
  { type: "load"; engine: VoiceEngine } | { type: "speak"; id: number; text: string };
export type VoiceReply =
  | { type: "progress"; loaded: number; total: number }
  | { type: "ready" }
  | { type: "audio"; id: number; samples: Float32Array; rate: number }
  | { type: "error"; id?: number | undefined; message: string };

const post = (reply: VoiceReply, transfer: Transferable[] = []) =>
  (self as DedicatedWorkerGlobalScope).postMessage(reply, transfer);

const threads = () =>
  self.crossOriginIsolated ? Math.min(4, navigator.hardwareConcurrency || 1) : 1;

type Speak = (text: string) => Promise<{ samples: Float32Array; rate: number }>;
let speak: Speak | null = null;

// ---------------- Piper ----------------

interface PiperConfig {
  audio: { sample_rate: number };
  inference: { noise_scale: number; length_scale: number; noise_w: number };
  phoneme_id_map: Record<string, number[]>;
}

async function loadPiper(): Promise<Speak> {
  ort.env.wasm.wasmPaths = ORT_WASM_PATH;
  ort.env.wasm.numThreads = threads();
  const config: PiperConfig = await (await fetch(PIPER_CONFIG_URL)).json();
  const model = await download(PIPER_MODEL_URL, (loaded, total) =>
    post({ type: "progress", loaded, total }),
  );
  const session = await ort.InferenceSession.create(new Uint8Array(model), {
    executionProviders: ["wasm"],
    graphOptimizationLevel: "all",
  });
  const ids = config.phoneme_id_map;
  const { noise_scale, length_scale, noise_w } = config.inference;

  return async (text) => {
    // The phonemizer drops punctuation, but Piper uses it for pauses and
    // tone, so phonemize each stretch between punctuation marks and put the
    // marks back: "kˈɛɹfəl, ðɛɹz ɐ tʃˈɛɹ ... juː."
    let phonemes = "";
    for (const [, words, marks] of text.matchAll(/([^,.;:!?]+)([,.;:!?]*)/g)) {
      const sounds = (await phonemize(words ?? "", "en-us")).join(" ").trim();
      if (sounds) phonemes += `${sounds}${marks ?? ""} `;
    }
    // Same as piper's phonemes_to_ids: start, then each sound followed by a pad, then end.
    const input: number[] = [...(ids["^"] ?? []), ...(ids["_"] ?? [])];
    for (const sound of phonemes.trim().normalize("NFD")) {
      const id = ids[sound];
      if (!id) continue; // a sound this voice doesn't know
      input.push(...id, ...(ids["_"] ?? []));
    }
    input.push(...(ids["$"] ?? []));
    const out = await session.run({
      input: new ort.Tensor("int64", BigInt64Array.from(input, BigInt), [1, input.length]),
      input_lengths: new ort.Tensor("int64", BigInt64Array.from([BigInt(input.length)]), [1]),
      scales: new ort.Tensor(
        "float32",
        Float32Array.from([noise_scale, length_scale, noise_w]),
        [3],
      ),
    });
    const audio = out[session.outputNames[0]!]!.data as Float32Array;
    return { samples: new Float32Array(audio), rate: config.audio.sample_rate };
  };
}

// ---------------- Kokoro ----------------

async function loadKokoro(): Promise<Speak> {
  const [{ KokoroTTS }, { env }] = await Promise.all([
    import("kokoro-js"),
    import("@huggingface/transformers"),
  ]);
  if (env.backends.onnx.wasm) {
    env.backends.onnx.wasm.wasmPaths = ORT_WASM_PATH;
    env.backends.onnx.wasm.numThreads = threads();
  }
  const files = new Map<string, [number, number]>();
  const tts = await KokoroTTS.from_pretrained(VOICE_MODEL, {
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
  });
  return async (text) => {
    const audio = await tts.generate(text, { voice: VOICE_NAME });
    return { samples: audio.audio as Float32Array, rate: audio.sampling_rate };
  };
}

self.onmessage = async (event: MessageEvent<VoiceRequest>) => {
  const message = event.data;
  try {
    if (message.type === "load") {
      speak = message.engine === "kokoro" ? await loadKokoro() : await loadPiper();
      post({ type: "ready" });
    } else if (message.type === "speak" && speak) {
      const { samples, rate } = await speak(message.text);
      post({ type: "audio", id: message.id, samples, rate }, [samples.buffer]);
    }
  } catch (error) {
    post({
      type: "error",
      id: message.type === "speak" ? message.id : undefined,
      message: error instanceof Error ? error.message : String(error),
    });
  }
};
