/**
 * theia-live.ts — the browser side of Theia's live demo (/live).
 *
 * Talks to the Theia server running on the project laptop (device/server)
 * over a WebSocket:
 *   - sends a few camera frames per second, one at a time: the next frame is
 *     only sent after the server says "frame_done", so old frames are dropped
 *     instead of queueing up;
 *   - while the talk button is held, sends microphone audio (16 kHz, 16-bit);
 *   - plays ONLY the audio the server sends. It never uses speechSynthesis or
 *     the Web Speech API, so Theia always sounds like Theia;
 *   - stops whatever is playing when the server says "stop" (a hazard warning
 *     is coming next);
 *   - if the connection drops, plays a pre-recorded "Theia is offline" clip,
 *     so silence is never mistaken for a clear path.
 *
 * Nothing is recorded or stored by the page. The access code is only sent to
 * the server, never saved.
 */

export type LiveStatus = "idle" | "connecting" | "live" | "offline" | "error";

export interface LiveEvents {
  onStatus: (status: LiveStatus, message: string) => void;
  onCaption: (text: string) => void;
  onHeard: (text: string) => void;
}

const FRAMES_PER_SECOND = 4;
const FRAME_WIDTH = 640; // pixels; enough for detection, small to upload
const SILENCE_LIMIT_MS = 6000; // no message for this long = connection lost
const MIC_RATE = 16000;
const OFFLINE_CLIP = "/theia-offline.wav";

const FRAME = 1;
const AUDIO_IN = 2;
const AUDIO_OUT = 3;

/** "abc.trycloudflare.com" or "https://abc.trycloudflare.com" -> "wss://abc.trycloudflare.com/ws" */
export function toSocketUrl(address: string): string {
  const trimmed = address.trim().replace(/\/+$/, "");
  const withScheme = /^[a-z]+:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`;
  const url = new URL(withScheme);
  url.protocol = url.protocol === "http:" || url.protocol === "ws:" ? "ws:" : "wss:";
  url.pathname = "/ws";
  return url.toString();
}

/** Float samples at `fromRate` -> 16 kHz 16-bit PCM (averaging, which also smooths). */
export function toPcm16(input: Float32Array, fromRate: number): Int16Array {
  const ratio = fromRate / MIC_RATE;
  const out = new Int16Array(Math.floor(input.length / ratio));
  for (let i = 0; i < out.length; i++) {
    const start = Math.floor(i * ratio);
    const end = Math.min(input.length, Math.floor((i + 1) * ratio));
    let sum = 0;
    for (let j = start; j < end; j++) sum += input[j] ?? 0;
    const sample = Math.max(-1, Math.min(1, sum / Math.max(1, end - start)));
    out[i] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
  }
  return out;
}

const ERRORS: Record<string, string> = {
  wrong_code: "That access code isn't right.",
  busy: "Someone else is using Theia right now. Please try again in a few minutes.",
};

export class TheiaLiveClient {
  private events: LiveEvents;
  private socket: WebSocket | null = null;
  private stream: MediaStream | null = null;
  private audio: AudioContext | null = null;
  private offlineClip: AudioBuffer | null = null;
  private video: HTMLVideoElement | null = null;
  private canvas = typeof document !== "undefined" ? document.createElement("canvas") : null;
  private mic: ScriptProcessorNode | null = null;
  private frameTimer = 0;
  private watchdog = 0;
  private canSendFrame = false;
  private talking = false;
  private live = false;
  private lastMessageAt = 0;
  private queue: { buffer: AudioBuffer; caption: string }[] = [];
  private current: AudioBufferSourceNode | null = null;
  private pendingCaption = "";

  constructor(events: LiveEvents) {
    this.events = events;
  }

  /** Must be called from a click: browsers only allow sound and the camera after one. */
  async start(address: string, code: string, video: HTMLVideoElement): Promise<void> {
    this.stop();
    this.events.onStatus("connecting", "Asking for your camera and microphone…");
    this.audio = new AudioContext();
    await this.audio.resume(); // "unlocks" sound on phones
    try {
      // Load the offline clip first, so it can play even if the server never answers.
      const clip = await fetch(OFFLINE_CLIP);
      this.offlineClip = await this.audio.decodeAudioData(await clip.arrayBuffer());
    } catch {
      this.offlineClip = null;
    }

    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        // The rear camera on phones: Theia should see what's in front of you.
        video: {
          facingMode: { ideal: "environment" },
          width: { ideal: 1280 },
          height: { ideal: 720 },
        },
        audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 },
      });
    } catch {
      this.events.onStatus(
        "error",
        "Theia needs the camera and microphone. Please allow them and try again.",
      );
      return;
    }
    this.video = video;
    video.srcObject = this.stream;
    await video.play().catch(() => undefined);
    this.setUpMicrophone();

    let url: string;
    try {
      url = toSocketUrl(address);
    } catch {
      this.events.onStatus("error", "That server address doesn't look right.");
      return;
    }
    this.events.onStatus("connecting", "Connecting to Theia…");
    const socket = new WebSocket(url);
    socket.binaryType = "arraybuffer";
    this.socket = socket;
    socket.onopen = () => socket.send(JSON.stringify({ type: "hello", code }));
    socket.onmessage = (event) => this.handleMessage(event.data);
    socket.onclose = () => this.connectionLost();
    socket.onerror = () => this.connectionLost();
  }

  /** Hold-to-talk: the button went down. */
  startTalking(): void {
    if (!this.live || this.talking) return;
    this.talking = true;
    this.stopPlayback(); // don't talk over the user
    this.chime(true);
    this.send(JSON.stringify({ type: "talk_start" }));
  }

  /** Hold-to-talk: the button came up. */
  stopTalking(): void {
    if (!this.talking) return;
    this.talking = false;
    this.chime(false);
    this.send(JSON.stringify({ type: "talk_end" }));
  }

  /** End the session and release the camera and microphone. */
  stop(): void {
    this.live = false;
    window.clearInterval(this.frameTimer);
    window.clearInterval(this.watchdog);
    if (this.socket) {
      this.socket.onclose = null;
      this.socket.onerror = null;
      this.socket.close();
      this.socket = null;
    }
    this.stopPlayback();
    this.mic?.disconnect();
    this.mic = null;
    this.stream?.getTracks().forEach((track) => track.stop());
    this.stream = null;
    if (this.video) this.video.srcObject = null;
    void this.audio?.close();
    this.audio = null;
  }

  // ---------------- Messages from the server ----------------

  private handleMessage(data: string | ArrayBuffer): void {
    this.lastMessageAt = Date.now();
    if (typeof data !== "string") {
      const bytes = new Uint8Array(data);
      if (bytes[0] === AUDIO_OUT) void this.enqueueSpeech(data.slice(1));
      return;
    }
    const message = JSON.parse(data);
    switch (message.type) {
      case "ready":
        this.live = true;
        this.canSendFrame = true;
        this.frameTimer = window.setInterval(() => this.sendFrame(), 1000 / FRAMES_PER_SECOND);
        this.watchdog = window.setInterval(() => this.checkAlive(), 1000);
        this.events.onStatus("live", "Theia is live. Point your camera around.");
        break;
      case "error":
        this.events.onStatus("error", ERRORS[message.reason] ?? "Theia refused the connection.");
        if (this.socket) this.socket.onclose = null; // a refusal is not "offline"
        break;
      case "frame_done":
        this.canSendFrame = true;
        break;
      case "speech":
        this.pendingCaption = message.text;
        break;
      case "stop":
        this.stopPlayback();
        break;
      case "heard":
        this.events.onHeard(message.text);
        break;
    }
  }

  private checkAlive(): void {
    if (this.live && Date.now() - this.lastMessageAt > SILENCE_LIMIT_MS) this.connectionLost();
  }

  private connectionLost(): void {
    if (!this.live) {
      // Never got going: the server is off or the address is wrong.
      if (this.socket)
        this.events.onStatus(
          "error",
          "Couldn't reach Theia. The server may be off, or the address may be wrong.",
        );
      this.playOfflineClip();
      this.stopKeepingMedia();
      return;
    }
    this.live = false;
    this.events.onStatus(
      "offline",
      "Connection lost. Theia is offline, so please don't rely on it.",
    );
    this.playOfflineClip();
    this.stopKeepingMedia();
  }

  /** Stop everything except the audio context, which plays the offline clip. */
  private stopKeepingMedia(): void {
    window.clearInterval(this.frameTimer);
    window.clearInterval(this.watchdog);
    if (this.socket) {
      this.socket.onclose = null;
      this.socket.onerror = null;
      this.socket.close();
      this.socket = null;
    }
    this.mic?.disconnect();
    this.mic = null;
    this.stream?.getTracks().forEach((track) => track.stop());
    this.stream = null;
  }

  // ---------------- Camera ----------------

  private sendFrame(): void {
    const video = this.video;
    const canvas = this.canvas;
    if (!this.live || !this.canSendFrame || !video || !canvas || !video.videoWidth) return;
    this.canSendFrame = false;
    canvas.width = FRAME_WIDTH;
    canvas.height = Math.round((video.videoHeight / video.videoWidth) * FRAME_WIDTH);
    canvas.getContext("2d")?.drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      async (blob) => {
        if (!blob) {
          this.canSendFrame = true;
          return;
        }
        const jpeg = new Uint8Array(await blob.arrayBuffer());
        const message = new Uint8Array(jpeg.length + 1);
        message[0] = FRAME;
        message.set(jpeg, 1);
        this.send(message);
      },
      "image/jpeg",
      0.7,
    );
  }

  // ---------------- Microphone ----------------

  private setUpMicrophone(): void {
    if (!this.audio || !this.stream) return;
    const source = this.audio.createMediaStreamSource(this.stream);
    // ScriptProcessorNode is old but works in every browser without a
    // separate worklet file; 4096 samples is ~85 ms per chunk.
    const processor = this.audio.createScriptProcessor(4096, 1, 1);
    processor.onaudioprocess = (event) => {
      if (!this.talking) return;
      const pcm = toPcm16(event.inputBuffer.getChannelData(0), this.audio!.sampleRate);
      const message = new Uint8Array(pcm.byteLength + 1);
      message[0] = AUDIO_IN;
      message.set(new Uint8Array(pcm.buffer), 1);
      this.send(message);
    };
    // The processor only runs when connected to the output; a silent gain
    // keeps the microphone from being heard in the speakers.
    const silent = this.audio.createGain();
    silent.gain.value = 0;
    source.connect(processor);
    processor.connect(silent);
    silent.connect(this.audio.destination);
    this.mic = processor;
  }

  // ---------------- Speech playback ----------------

  private async enqueueSpeech(wav: ArrayBuffer): Promise<void> {
    if (!this.audio) return;
    const caption = this.pendingCaption;
    const buffer = await this.audio.decodeAudioData(wav);
    this.queue.push({ buffer, caption });
    if (!this.current) this.playNext();
  }

  private playNext(): void {
    const next = this.queue.shift();
    if (!next || !this.audio) {
      this.current = null;
      return;
    }
    const source = this.audio.createBufferSource();
    source.buffer = next.buffer;
    source.connect(this.audio.destination);
    source.onended = () => {
      if (this.current === source) this.playNext();
    };
    this.current = source;
    source.start();
    if (next.caption) this.events.onCaption(next.caption);
  }

  private stopPlayback(): void {
    this.queue = [];
    const current = this.current;
    this.current = null;
    try {
      current?.stop();
    } catch {
      /* already stopped */
    }
  }

  private playOfflineClip(): void {
    this.stopPlayback();
    if (!this.audio || !this.offlineClip) return;
    const source = this.audio.createBufferSource();
    source.buffer = this.offlineClip;
    source.connect(this.audio.destination);
    source.start();
  }

  /** Two short notes: rising = "listening", falling = "got it". */
  private chime(rising: boolean): void {
    if (!this.audio) return;
    const notes = rising ? [660, 880] : [880, 660];
    notes.forEach((frequency, i) => {
      const start = this.audio!.currentTime + i * 0.08;
      const oscillator = this.audio!.createOscillator();
      const gain = this.audio!.createGain();
      oscillator.frequency.value = frequency;
      gain.gain.setValueAtTime(0.0001, start);
      gain.gain.exponentialRampToValueAtTime(0.2, start + 0.01);
      gain.gain.exponentialRampToValueAtTime(0.0001, start + 0.08);
      oscillator.connect(gain).connect(this.audio!.destination);
      oscillator.start(start);
      oscillator.stop(start + 0.09);
    });
  }

  private send(message: string | Uint8Array): void {
    if (this.socket?.readyState === WebSocket.OPEN) this.socket.send(message);
  }
}
