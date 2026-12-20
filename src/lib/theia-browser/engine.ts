/**
 * engine.ts — the in-browser Theia (/demo), everything on the visitor's own
 * device: no server, no account, no access code.
 *
 *   camera -> vision.worker (detector + depth) -> World (tracking, nearness,
 *   approaching) -> Announcer (hazards first, new things once) -> Speaker
 *   hold to talk -> Microphone -> ears.worker (Whisper) -> answers -> Speaker
 *                   small talk and open questions -> brain.worker (Gemma 3 1B) -> Speaker
 *
 * Nothing is recorded, stored or uploaded: frames and speech live only as
 * long as it takes to look at or listen to them.
 */

import { Announcer, ViewMonitor } from "./announcer";
import { answer, thingAskedAbout } from "./answers";
import { allowed, clean, contextMessage, HISTORY_TURNS, type Turn } from "./brain";
import type { BrainReply, BrainRequest } from "./brain.worker";
import {
  ANNOUNCE_NEW_OBJECTS,
  MIN_FRAME_GAP_MS,
  MIN_SPEECH_S,
  MIC_RATE,
  type VoiceEngine,
} from "./config";
import type { EarsReply, EarsRequest } from "./ears.worker";
import { Microphone } from "./microphone";
import * as persona from "./persona";
import { World, type Scene } from "./scene";
import { Speaker } from "./speaker";
import { splitWatchTag } from "./style";
import type { DepthPicture, VisionReply, VisionRequest } from "./vision.worker";
import type { VoiceReply, VoiceRequest } from "./voice.worker";

export type DemoStatus = "idle" | "loading" | "live" | "error";
export type Part = "eyes" | "voice" | "ears" | "brain";
export interface PartProgress {
  loaded: number;
  total: number;
  ready: boolean;
  failed?: boolean;
}

export interface DemoEvents {
  onStatus: (status: DemoStatus, message: string) => void;
  onProgress: (part: Part, progress: PartProgress) => void;
  onCaption: (text: string) => void;
  onHeard: (text: string) => void;
  onEarsReady: (ready: boolean) => void;
  /** "listening" while the talk button is held, "thinking" while working out a reply. */
  onMood: (mood: "listening" | "thinking" | null) => void;
  onScene: (
    scene: Scene,
    depth: DepthPicture | null,
    info: { mirror: boolean; ms: number; backend: string },
  ) => void;
}

// Workers live as long as the page, so stopping and starting again is instant.
let vision: Worker | null = null;
// One voice worker per voice (Piper, Kokoro), loaded the first time it's chosen.
const voices = new Map<VoiceEngine, { worker: Worker; ready: Promise<void> }>();
let ears: Worker | null = null;
let visionReady: Promise<{ backend: string; labels: string[] }> | null = null;
let earsReady: Promise<void> | null = null;
let brain: Worker | null = null;
let brainReady: Promise<void> | null = null;

const WATCH_FOR_S = 90; // "find the door" keeps looking this long

export class TheiaBrowser {
  private audio: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private mic: Microphone | null = null;
  private speaker: Speaker | null = null;
  private video: HTMLVideoElement | null = null;
  private world = new World();
  private announcer = new Announcer();
  private view = new ViewMonitor();
  private running = false;
  private mirror = false;
  private backend = "";
  private labels: string[] = [];
  private earsOk = false;
  private brainOk = false;
  private history: Turn[] = [];
  private asking = 0; // id of the question the brain is answering, 0 = none
  private talking = false;
  private nextHeardId = 1;
  private watchFor: { label: string; until: number } | null = null;
  private describeNew = ANNOUNCE_NEW_OBJECTS; // false = quiet: hazards only
  private frameTimer = 0;

  constructor(private events: DemoEvents) {}

  async start(video: HTMLVideoElement, voiceEngine: VoiceEngine = "piper"): Promise<void> {
    if (this.running) return;
    this.running = true;
    this.video = video;
    this.events.onStatus("loading", "Asking for your camera and microphone…");
    // Made on the Start click, so the browser lets it play sound.
    this.audio = new AudioContext();
    void this.audio.resume();

    try {
      this.stream = await openCamera();
    } catch (error) {
      this.running = false;
      this.events.onStatus("error", cameraProblem(error));
      return;
    }
    const track = this.stream.getVideoTracks()[0]!;
    // A selfie camera (laptop webcam) shows a mirror image: flip it, so "on
    // your left" means the user's left. A phone's back camera isn't mirrored.
    this.mirror = track.getSettings().facingMode !== "environment";
    track.addEventListener("ended", () => {
      if (!this.running) return;
      this.speaker?.say(persona.CAMERA_LOST, { hazard: true });
      this.events.onStatus("error", "The camera stopped. Press Stop, then Start again.");
      this.running = false;
    });
    video.srcObject = this.stream;
    video.muted = true;
    await video.play().catch(() => undefined);

    if (this.stream.getAudioTracks().length) this.mic = new Microphone(this.audio, this.stream);

    this.events.onStatus(
      "loading",
      "Waking Theia up. The first visit downloads her models; after that she starts quickly.",
    );
    const voice = startVoice(voiceEngine, this.events);
    this.speaker = new Speaker(this.audio, voice.worker, (text) => this.events.onCaption(text));
    voice.ready.then(
      () => {
        if (this.speaker) this.speaker.voiceReady = true;
      },
      () => undefined,
    );

    try {
      const [{ backend, labels }] = await Promise.all([
        startVision(this.events),
        this.speaker.loadClips(voiceEngine),
      ]);
      this.backend = backend;
      this.labels = labels;
    } catch (error) {
      this.stop();
      this.events.onStatus(
        "error",
        `Theia couldn't load: ${error instanceof Error ? error.message : error}. Please reload the page and try again.`,
      );
      return;
    }
    if (!this.running) return;

    // The ears load after the eyes, so the camera starts sooner.
    // Then the brain, the biggest download: until it's ready, small talk
    // gets the keyword answers.
    startEars(this.events)
      .then(() => {
        this.earsOk = Boolean(this.mic);
        this.events.onEarsReady(this.earsOk);
      })
      .catch(() => this.events.onEarsReady(false))
      .finally(() => {
        if (!this.running) return;
        startBrain(this.events).then(
          () => (this.brainOk = true),
          () => (this.brainOk = false),
        );
      });

    this.events.onStatus(
      "live",
      this.mic
        ? "Theia is looking. Hold the talk button to ask her something."
        : "Theia is looking. (No microphone, so she can't hear you.)",
    );
    this.speaker.say(persona.randomPick(persona.WEB_GREETINGS));
    this.world.reset();
    this.announcer = new Announcer(undefined, this.describeNew);
    this.view = new ViewMonitor();
    this.sendFrame();
  }

  stop(): void {
    this.running = false;
    window.clearTimeout(this.frameTimer);
    this.speaker?.stop();
    this.speaker = null;
    this.mic?.close();
    this.mic = null;
    for (const t of this.stream?.getTracks() ?? []) t.stop();
    this.stream = null;
    if (this.video) this.video.srcObject = null;
    void this.audio?.close();
    this.audio = null;
    this.talking = false;
    this.watchFor = null;
    this.interruptBrain();
    this.history = [];
    this.events.onMood(null);
  }

  /** Describe new things as they appear (true), or only warn about hazards (false). */
  setDescribeNew(on: boolean): void {
    this.describeNew = on;
    this.announcer.announceNew = on;
  }

  startTalking(): void {
    if (!this.running || !this.mic || this.talking) return;
    this.talking = true;
    // The user wants to talk: stop the current answer (warnings still come through).
    this.speaker?.stop();
    this.interruptBrain();
    this.mic.start();
    this.events.onMood("listening");
  }

  stopTalking(): void {
    if (!this.talking || !this.mic) return;
    this.talking = false;
    const samples = this.mic.stop();
    this.events.onMood(null);
    if (samples.length / MIC_RATE < MIN_SPEECH_S) return; // an accidental tap
    if (!this.earsOk || !ears) {
      this.speaker?.say("Give me a moment, I'm still getting my ears ready.");
      return;
    }
    this.events.onMood("thinking");
    const id = this.nextHeardId++;
    const listener = (event: MessageEvent<EarsReply>) => {
      const reply = event.data;
      if (!("id" in reply) || reply.id !== id) return;
      ears?.removeEventListener("message", listener);
      if (!this.running || this.talking) return;
      const text = reply.type === "heard" ? reply.text : "";
      this.events.onHeard(text);
      const scene = this.world.snapshot();
      const now = new Date();
      const response = answer(text, scene, now, this.labels);
      this.watchFor = response.watchFor
        ? { label: response.watchFor, until: performance.now() / 1000 + WATCH_FOR_S }
        : null;
      if (response.chat && this.brainOk && brain) {
        this.askBrain(contextMessage(text, scene, now), response.text);
        return;
      }
      this.events.onMood(null);
      this.speaker?.say(response.text);
      this.remember(contextMessage(text, scene, now), response.text);
    };
    ears.addEventListener("message", listener);
    ears.postMessage({ type: "hear", id, samples } satisfies EarsRequest, [samples.buffer]);
  }

  // ---------------- Conversation ----------------

  /**
   * Ask the language model, speaking each sentence as it arrives. Sentences
   * that break Theia's rules are dropped; if nothing usable comes back (or
   * the brain fails), the keyword answer is said instead.
   */
  private askBrain(message: string, fallback: string): void {
    if (!brain) return;
    const id = this.nextHeardId++;
    this.asking = id;
    let spoken = "";
    const listener = (event: MessageEvent<BrainReply>) => {
      const reply = event.data;
      if (!("id" in reply) || reply.id !== id) return;
      // Dropped: the user started talking again, or pressed Stop.
      const wanted = this.running && this.asking === id;
      if (reply.type === "sentence") {
        // "[watch: bus]": the brain asks to look out for something.
        const [text, thing] = splitWatchTag(reply.text);
        const label = wanted && thing ? thingAskedAbout(thing.toLowerCase(), this.labels) : null;
        if (label) this.watchFor = { label, until: performance.now() / 1000 + WATCH_FOR_S };
        const sentence = clean(text);
        if (!wanted || !sentence || !allowed(sentence)) return;
        if (!spoken) this.events.onMood(null);
        spoken += (spoken ? " " : "") + sentence;
        this.speaker?.say(sentence);
        return;
      }
      brain?.removeEventListener("message", listener);
      if (reply.type === "error")
        console.warn("Theia's brain failed on a question:", reply.message);
      if (!wanted) return;
      this.asking = 0;
      this.events.onMood(null);
      if (!spoken) {
        spoken = fallback;
        this.speaker?.say(fallback);
      }
      this.remember(message, spoken);
    };
    brain.addEventListener("message", listener);
    brain.postMessage({
      type: "ask",
      id,
      messages: [...this.history, { role: "user", content: message }],
    } satisfies BrainRequest);
  }

  private interruptBrain(): void {
    if (!this.asking) return;
    this.asking = 0;
    brain?.postMessage({ type: "stop" } satisfies BrainRequest);
  }

  /** Text-only memory of the last few exchanges, like the laptop's brain. */
  private remember(question: string, said: string): void {
    this.history.push({ role: "user", content: question }, { role: "assistant", content: said });
    this.history = this.history.slice(-2 * HISTORY_TURNS);
  }

  // ---------------- The camera loop ----------------

  private sendFrame = async (): Promise<void> => {
    if (!this.running || !vision || !this.video) return;
    const video = this.video;
    if (video.readyState < 2 || !video.videoWidth) {
      this.frameTimer = window.setTimeout(this.sendFrame, 100);
      return;
    }
    const sentAt = performance.now();
    let bitmap: ImageBitmap;
    try {
      bitmap = await createImageBitmap(video);
    } catch {
      this.frameTimer = window.setTimeout(this.sendFrame, 200);
      return;
    }
    const reply = await new Promise<VisionReply>((resolve) => {
      const listener = (event: MessageEvent<VisionReply>) => {
        if (event.data.type !== "result" && event.data.type !== "error") return;
        vision?.removeEventListener("message", listener);
        resolve(event.data);
      };
      vision!.addEventListener("message", listener);
      vision!.postMessage({ type: "frame", bitmap, mirror: this.mirror } satisfies VisionRequest, [
        bitmap,
      ]);
    });
    if (!this.running) return;
    if (reply.type === "result") this.handle(reply);
    else if (reply.type === "error") console.warn("Theia's eyes failed on a frame:", reply.message);
    const wait = Math.max(0, MIN_FRAME_GAP_MS - (performance.now() - sentAt));
    this.frameTimer = window.setTimeout(this.sendFrame, wait);
  };

  private handle(result: Extract<VisionReply, { type: "result" }>): void {
    const now = performance.now() / 1000;
    const viewMessage = this.view.update(result.view, now);
    if (viewMessage) this.speaker?.say(viewMessage, { hazard: true });
    const scene = this.world.update(this.view.canSee ? result.detections : [], now);
    this.events.onScene(scene, result.depth, {
      mirror: this.mirror,
      ms: result.ms,
      backend: this.backend,
    });
    if (!this.view.canSee) return;

    for (const u of this.announcer.update(scene, now)) {
      // While the user is talking, only warnings are spoken.
      if (this.talking && !u.hazard) continue;
      this.speaker?.say(u.text, { hazard: u.hazard, droppable: !u.hazard });
    }

    if (this.watchFor) {
      const found = scene.objects.find((o) => o.label === this.watchFor!.label);
      if (found) {
        this.speaker?.say(
          `There it is: ${persona.noun(found.label)} ${persona.PLACES[found.position]}${found.nearness === "close" ? ", and it's close" : ""}.`,
        );
        this.watchFor = null;
      } else if (now > this.watchFor.until) {
        this.watchFor = null;
      }
    }
  }
}

// ---------------- Camera ----------------

async function openCamera(): Promise<MediaStream> {
  const video = {
    facingMode: { ideal: "environment" },
    width: { ideal: 1280 },
    height: { ideal: 720 },
  };
  const audio = { channelCount: 1, echoCancellation: true, noiseSuppression: true };
  try {
    return await navigator.mediaDevices.getUserMedia({ video, audio });
  } catch (error) {
    // No microphone (or it was refused): Theia can still see and speak.
    if (error instanceof DOMException && error.name === "NotAllowedError") throw error;
    return navigator.mediaDevices.getUserMedia({ video });
  }
}

function cameraProblem(error: unknown): string {
  const name = error instanceof DOMException ? error.name : "";
  if (name === "NotAllowedError")
    return "Theia needs your camera (and microphone, to hear you). Please allow them in your browser and press Start again.";
  if (name === "NotFoundError") return "No camera was found on this device.";
  if (!window.isSecureContext) return "The camera only works on a secure (https) page.";
  return "Theia couldn't open your camera. Close other apps using it and try again.";
}

// ---------------- Workers ----------------

function startVision(events: DemoEvents) {
  if (!vision) {
    vision = new Worker(new URL("./vision.worker.ts", import.meta.url), { type: "module" });
    const sizes = { detector: [0, 0], depth: [0, 0] };
    visionReady = new Promise((resolve, reject) => {
      const listener = (event: MessageEvent<VisionReply>) => {
        const reply = event.data;
        if (reply.type === "progress") {
          sizes[reply.file] = [reply.loaded, reply.total];
          events.onProgress("eyes", {
            loaded: sizes.detector[0]! + sizes.depth[0]!,
            total: sizes.detector[1]! + sizes.depth[1]!,
            ready: false,
          });
        } else if (reply.type === "ready") {
          vision?.removeEventListener("message", listener);
          events.onProgress("eyes", { loaded: 1, total: 1, ready: true });
          resolve({ backend: reply.backend, labels: reply.labels });
        } else if (reply.type === "error") {
          vision?.removeEventListener("message", listener);
          events.onProgress("eyes", { loaded: 0, total: 0, ready: false, failed: true });
          vision?.terminate();
          vision = null;
          reject(new Error(reply.message));
        }
      };
      vision!.addEventListener("message", listener);
    });
    vision.postMessage({ type: "load" } satisfies VisionRequest);
  }
  void visionReady!.then(
    () => events.onProgress("eyes", { loaded: 1, total: 1, ready: true }),
    () => undefined,
  );
  return visionReady!;
}

function startVoice(engine: VoiceEngine, events: DemoEvents) {
  let voice = voices.get(engine);
  if (!voice) {
    const worker = new Worker(new URL("./voice.worker.ts", import.meta.url), { type: "module" });
    const ready = new Promise<void>((resolve, reject) => {
      const listener = (event: MessageEvent<VoiceReply>) => {
        const reply = event.data;
        if (reply.type === "progress") events.onProgress("voice", { ...reply, ready: false });
        else if (reply.type === "ready") {
          worker.removeEventListener("message", listener);
          events.onProgress("voice", { loaded: 1, total: 1, ready: true });
          resolve();
        } else if (reply.type === "error" && reply.id === undefined) {
          worker.removeEventListener("message", listener);
          console.warn("Theia's voice failed to load:", reply.message);
          events.onProgress("voice", { loaded: 0, total: 0, ready: false, failed: true });
          voices.delete(engine); // try again on the next Start
          reject(new Error(reply.message));
        }
      };
      worker.addEventListener("message", listener);
    });
    worker.postMessage({ type: "load", engine } satisfies VoiceRequest);
    voice = { worker, ready };
    voices.set(engine, voice);
  } else {
    void voice.ready.then(
      () => events.onProgress("voice", { loaded: 1, total: 1, ready: true }),
      () => undefined,
    );
  }
  return voice;
}

function startEars(events: DemoEvents) {
  if (!ears) {
    ears = new Worker(new URL("./ears.worker.ts", import.meta.url), { type: "module" });
    earsReady = new Promise((resolve, reject) => {
      const listener = (event: MessageEvent<EarsReply>) => {
        const reply = event.data;
        if (reply.type === "progress") events.onProgress("ears", { ...reply, ready: false });
        else if (reply.type === "ready") {
          ears?.removeEventListener("message", listener);
          events.onProgress("ears", { loaded: 1, total: 1, ready: true });
          resolve();
        } else if (reply.type === "error" && reply.id === undefined) {
          ears?.removeEventListener("message", listener);
          console.warn("Theia's ears failed to load:", reply.message);
          events.onProgress("ears", { loaded: 0, total: 0, ready: false, failed: true });
          reject(new Error(reply.message));
        }
      };
      ears!.addEventListener("message", listener);
    });
    ears.postMessage({ type: "load" } satisfies EarsRequest);
  }
  void earsReady!.then(
    () => events.onProgress("ears", { loaded: 1, total: 1, ready: true }),
    () => undefined,
  );
  return earsReady!;
}

function startBrain(events: DemoEvents) {
  if (!brain) {
    brain = new Worker(new URL("./brain.worker.ts", import.meta.url), { type: "module" });
    brainReady = new Promise((resolve, reject) => {
      const listener = (event: MessageEvent<BrainReply>) => {
        const reply = event.data;
        if (reply.type === "progress") events.onProgress("brain", { ...reply, ready: false });
        else if (reply.type === "ready") {
          brain?.removeEventListener("message", listener);
          events.onProgress("brain", { loaded: 1, total: 1, ready: true });
          resolve();
        } else if (reply.type === "error" && reply.id === undefined) {
          brain?.removeEventListener("message", listener);
          console.warn("Theia's brain failed to load:", reply.message);
          events.onProgress("brain", { loaded: 0, total: 0, ready: false, failed: true });
          brain?.terminate();
          brain = null;
          reject(new Error(reply.message));
        }
      };
      brain!.addEventListener("message", listener);
    });
    brain.postMessage({ type: "load" } satisfies BrainRequest);
  }
  void brainReady!.then(
    () => events.onProgress("brain", { loaded: 1, total: 1, ready: true }),
    () => undefined,
  );
  return brainReady!;
}
