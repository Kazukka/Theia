/// <reference lib="webworker" />
/**
 * brain.worker.ts — Theia's conversation in the browser: Gemma 3 (1B), the
 * small sibling of the laptop's Gemma 3 (4B), through transformers.js on
 * WebGPU. Free and private: the model runs on the visitor's graphics card and
 * nothing is sent anywhere.
 *
 * Only on graphics cards with WebGPU and 16-bit maths (shader-f16): on a
 * plain processor a 1B model takes far too long per answer, and without
 * 16-bit maths the model is 1.7 GB instead of 1 GB. Other devices keep the
 * keyword answers (answers.ts).
 *
 * The answer is streamed: each sentence is posted as soon as it is complete,
 * so Theia starts speaking before the whole answer is written.
 */

import { BRAIN_MAX_TOKENS, BRAIN_MODEL, BRAIN_REVISION, ORT_WASM_PATH } from "./config";
import { SENTENCE_END, type Turn } from "./brain";
import { exampleTurns, GUIDE } from "./style";

export type BrainRequest =
  { type: "load" } | { type: "ask"; id: number; messages: Turn[] } | { type: "stop" };
export type BrainReply =
  | { type: "progress"; loaded: number; total: number }
  | { type: "ready" }
  | { type: "sentence"; id: number; text: string }
  | { type: "done"; id: number; text: string }
  | { type: "error"; id?: number | undefined; message: string };

const post = (reply: BrainReply) => (self as DedicatedWorkerGlobalScope).postMessage(reply);

type Lib = typeof import("@huggingface/transformers");
let lib: Lib | null = null;
let tokenizer: Awaited<ReturnType<Lib["AutoTokenizer"]["from_pretrained"]>> | null = null;
let model: Awaited<ReturnType<Lib["AutoModelForCausalLM"]["from_pretrained"]>> | null = null;
// The answer being written, so "stop" can cut it short. Questions are
// answered one at a time: a new one waits for the last to finish.
let stopping: InstanceType<Lib["InterruptableStoppingCriteria"]> | null = null;
let queue: Promise<void> = Promise.resolve();
const files = new Map<string, [number, number]>();

// transformers.js types generate()'s options narrower than it accepts.
type GenerateOptions = Parameters<NonNullable<typeof model>["generate"]>[0];

interface GpuAdapter {
  features: { has(name: string): boolean };
}

async function load() {
  const nav = navigator as Navigator & { gpu?: { requestAdapter(): Promise<GpuAdapter | null> } };
  const adapter = nav.gpu ? await nav.gpu.requestAdapter().catch(() => null) : null;
  if (!adapter?.features.has("shader-f16"))
    throw new Error("no WebGPU with 16-bit maths here, so Theia uses her simple answers");

  lib = await import("@huggingface/transformers");
  if (lib.env.backends.onnx.wasm) lib.env.backends.onnx.wasm.wasmPaths = ORT_WASM_PATH;
  const progress_callback = (p: {
    status: string;
    file?: string;
    loaded?: number;
    total?: number;
  }) => {
    if (p.status !== "progress" || !p.file) return;
    files.set(p.file, [p.loaded ?? 0, p.total ?? 0]);
    let loaded = 0;
    let total = 0;
    for (const [l, t] of files.values()) {
      loaded += l;
      total += t;
    }
    post({ type: "progress", loaded, total });
  };

  const revision = BRAIN_REVISION;
  tokenizer = await lib.AutoTokenizer.from_pretrained(BRAIN_MODEL, { revision, progress_callback });
  model = await lib.AutoModelForCausalLM.from_pretrained(BRAIN_MODEL, {
    revision,
    dtype: "q4f16",
    device: "webgpu",
    progress_callback,
  });

  // One tiny answer now, so the graphics card has compiled everything before
  // the first real question.
  const warm = tokenizer.apply_chat_template([{ role: "user", content: "Hi" }], {
    add_generation_prompt: true,
    return_dict: true,
  }) as Record<string, unknown>;
  await model.generate({ ...warm, max_new_tokens: 1 } as GenerateOptions);
  post({ type: "ready" });
}

async function ask(id: number, messages: Turn[]) {
  if (!lib || !tokenizer || !model) throw new Error("the brain isn't loaded");
  const stop = new lib.InterruptableStoppingCriteria();
  stopping = stop;
  const inputs = tokenizer.apply_chat_template(
    [{ role: "system", content: GUIDE }, ...exampleTurns(), ...messages],
    { add_generation_prompt: true, return_dict: true },
  ) as Record<string, unknown>;

  let answer = "";
  let pending = "";
  const streamer = new lib.TextStreamer(tokenizer, {
    skip_prompt: true,
    skip_special_tokens: true,
    callback_function: (piece: string) => {
      answer += piece;
      pending += piece;
      const parts = pending.split(SENTENCE_END);
      pending = parts.pop() ?? "";
      for (const sentence of parts) {
        if (sentence.trim()) post({ type: "sentence", id, text: sentence.trim() });
      }
    },
  });
  await model.generate({
    ...inputs,
    max_new_tokens: BRAIN_MAX_TOKENS,
    do_sample: true,
    temperature: 0.7,
    top_k: 64,
    top_p: 0.95,
    streamer,
    stopping_criteria: stop,
  } as GenerateOptions);
  if (stopping === stop) stopping = null;
  if (pending.trim()) post({ type: "sentence", id, text: pending.trim() });
  post({ type: "done", id, text: answer.trim() });
}

self.onmessage = async (event: MessageEvent<BrainRequest>) => {
  const message = event.data;
  try {
    if (message.type === "load") await load();
    else if (message.type === "stop") stopping?.interrupt();
    else if (message.type === "ask") {
      const turn = queue.then(() => ask(message.id, message.messages));
      queue = turn.catch(() => undefined);
      await turn;
    }
  } catch (error) {
    post({
      type: "error",
      id: message.type === "ask" ? message.id : undefined,
      message: error instanceof Error ? error.message : String(error),
    });
  }
};
