/**
 * microphone.ts — collects microphone audio only while the talk button is
 * held, and hands it over as 16 kHz samples for Whisper. Nothing is kept
 * after that.
 */

import { MAX_SPEECH_S, MIC_RATE } from "./config";

export class Microphone {
  private chunks: Float32Array[] = [];
  private listening = false;
  private source: MediaStreamAudioSourceNode;
  private processor: ScriptProcessorNode;

  constructor(
    private audio: AudioContext,
    stream: MediaStream,
  ) {
    this.source = audio.createMediaStreamSource(stream);
    // ScriptProcessorNode is old but works in every browser without a
    // separate worklet file. Its output stays silent.
    this.processor = audio.createScriptProcessor(4096, 1, 1);
    this.processor.onaudioprocess = (event) => {
      if (!this.listening) return;
      this.chunks.push(new Float32Array(event.inputBuffer.getChannelData(0)));
      if (this.seconds() > MAX_SPEECH_S) this.listening = false; // longer speech is cut off
    };
    this.source.connect(this.processor);
    this.processor.connect(audio.destination);
  }

  start(): void {
    this.chunks = [];
    this.listening = true;
  }

  /** The speech since start(), at 16 kHz. */
  stop(): Float32Array {
    this.listening = false;
    const recorded = new Float32Array(this.chunks.reduce((n, c) => n + c.length, 0));
    let offset = 0;
    for (const chunk of this.chunks) {
      recorded.set(chunk, offset);
      offset += chunk.length;
    }
    this.chunks = [];
    return resample(recorded, this.audio.sampleRate, MIC_RATE);
  }

  close(): void {
    this.listening = false;
    this.source.disconnect();
    this.processor.disconnect();
  }

  private seconds(): number {
    return this.chunks.reduce((n, c) => n + c.length, 0) / this.audio.sampleRate;
  }
}

/** Shrink to a lower sample rate by averaging (which also smooths). */
export function resample(input: Float32Array, fromRate: number, toRate: number): Float32Array {
  if (fromRate === toRate) return input;
  const ratio = fromRate / toRate;
  const out = new Float32Array(Math.floor(input.length / ratio));
  for (let i = 0; i < out.length; i++) {
    const start = Math.floor(i * ratio);
    const end = Math.min(input.length, Math.max(start + 1, Math.floor((i + 1) * ratio)));
    let sum = 0;
    for (let j = start; j < end; j++) sum += input[j]!;
    out[i] = sum / (end - start);
  }
  return out;
}
