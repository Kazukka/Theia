/**
 * speaker.ts — everything Theia says goes through here, one sentence at a
 * time, in Theia's own voice (Piper or Kokoro). Never the browser's
 * speechSynthesis.
 *
 *   - Fixed sentences (warnings, greetings) are pre-recorded clips: they play
 *     at once, even before the voice model has loaded.
 *   - Anything else is generated in voice.worker.ts, sentence by
 *     sentence, so the first sentence starts while the rest is generated.
 *   - A warning stops whatever is playing and goes first.
 *   - A description that has waited too long describes an old scene, so it
 *     is dropped; answers to questions are never dropped.
 */

import { CLIPS_URL, STALE_SPEECH_S, type VoiceEngine } from "./config";
import type { VoiceReply, VoiceRequest } from "./voice.worker";

interface Job {
  text: string;
  queuedAt: number;
  droppable: boolean;
}

export class Speaker {
  private clips = new Map<string, AudioBuffer>();
  private queue: Job[] = [];
  private current: AudioBufferSourceNode | null = null;
  private busy = false;
  private generation = 0; // bumped by stop(): anything older is discarded
  private nextId = 1;
  private pending = new Map<number, (buffer: AudioBuffer | null) => void>();
  voiceReady = false;

  constructor(
    private audio: AudioContext,
    private voice: Worker,
    private onSpeak: (text: string) => void,
  ) {
    voice.addEventListener("message", (event: MessageEvent<VoiceReply>) => {
      const reply = event.data;
      if (reply.type === "audio") {
        const buffer = this.audio.createBuffer(1, reply.samples.length, reply.rate);
        buffer.copyToChannel(new Float32Array(reply.samples), 0);
        this.pending.get(reply.id)?.(buffer);
        this.pending.delete(reply.id);
      } else if (reply.type === "error" && reply.id !== undefined) {
        console.warn("Theia's voice failed on a sentence:", reply.message);
        this.pending.get(reply.id)?.(null);
        this.pending.delete(reply.id);
      }
    });
  }

  /** Download and decode every pre-recorded clip in this voice (about 2 MB). */
  async loadClips(engine: VoiceEngine): Promise<void> {
    const folder = `${CLIPS_URL}${engine}/`;
    const manifest: Record<string, string> = await (await fetch(`${folder}manifest.json`)).json();
    await Promise.all(
      Object.entries(manifest).map(async ([text, file]) => {
        const data = await (await fetch(folder + file)).arrayBuffer();
        this.clips.set(text, await this.audio.decodeAudioData(data));
      }),
    );
  }

  hasClip(text: string): boolean {
    return this.clips.has(text);
  }

  /** hazard: interrupt everything and say this now. droppable: an ordinary description. */
  say(text: string, { hazard = false, droppable = false } = {}): void {
    if (hazard) this.stop();
    this.queue.push({ text, queuedAt: performance.now() / 1000, droppable });
    void this.pump();
  }

  /** Stop talking and forget everything waiting. */
  stop(): void {
    this.generation++;
    this.queue = [];
    for (const resolve of this.pending.values()) resolve(null);
    this.pending.clear();
    try {
      this.current?.stop();
    } catch {
      // already stopped
    }
    this.current = null;
    this.busy = false;
  }

  get speaking(): boolean {
    return this.busy;
  }

  private async pump(): Promise<void> {
    if (this.busy) return;
    const job = this.queue.shift();
    if (!job) return;
    if (job.droppable && performance.now() / 1000 - job.queuedAt > STALE_SPEECH_S)
      return this.pump();
    // Wait for the voice model before generated speech (clips don't need it).
    if (!this.clips.has(job.text) && !this.voiceReady) {
      this.queue.unshift(job);
      setTimeout(() => void this.pump(), 300);
      return;
    }
    this.busy = true;
    const generation = this.generation;
    const buffers = this.buffersFor(job.text);
    let first = true;
    for (const next of buffers) {
      const buffer = await next;
      if (generation !== this.generation) return; // a warning or stop() replaced this
      if (!buffer) continue;
      if (first) {
        this.onSpeak(job.text);
        first = false;
      }
      await this.play(buffer, generation);
      if (generation !== this.generation) return;
    }
    this.busy = false;
    void this.pump();
  }

  /** One buffer per sentence; all are requested at once and arrive in order. */
  private buffersFor(text: string): Promise<AudioBuffer | null>[] {
    const clip = this.clips.get(text);
    if (clip) return [Promise.resolve(clip)];
    const sentences = text
      .match(/[^.!?]+[.!?]+["”’]?|[^.!?]+$/g)
      ?.map((s) => s.trim())
      .filter(Boolean) ?? [text];
    return sentences.map((sentence) => {
      const known = this.clips.get(sentence);
      if (known) return Promise.resolve(known);
      const id = this.nextId++;
      return new Promise<AudioBuffer | null>((resolve) => {
        this.pending.set(id, resolve);
        this.voice.postMessage({ type: "speak", id, text: sentence } satisfies VoiceRequest);
      });
    });
  }

  private play(buffer: AudioBuffer, generation: number): Promise<void> {
    return new Promise((resolve) => {
      if (generation !== this.generation) return resolve();
      const source = this.audio.createBufferSource();
      source.buffer = buffer;
      source.connect(this.audio.destination);
      source.onended = () => resolve();
      this.current = source;
      source.start();
    });
  }
}
