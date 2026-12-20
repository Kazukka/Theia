export const INITIAL_VOICE_ENABLED = false;
export const DEMO_INTERVAL_MS = 4200;

export const demoSteps = [
  { target: "person", line: "Hey! Someone’s in front of you." },
  { target: "person", line: "They appear to be smiling." },
  { target: "chair", line: "There’s a chair to your left." },
  { target: "door", line: "There’s a closed door ahead." },
] as const;

export function nextDemoStep(current: number): number | null {
  return current + 1 < demoSteps.length ? current + 1 : null;
}

export const developmentPhases = [
  { name: "Camera capture", status: "done" },
  { name: "Object detection", status: "done" },
  { name: "Voice output", status: "done" },
  { name: "Conversation", status: "done" },
  { name: "Live web demo", status: "done" },
  { name: "A friend: quiet, watchful, remembers", status: "done" },
  { name: "Voice navigation", status: "planned" },
  { name: "Wearable", status: "planned" },
] as const;
// ---------------- Research page content ----------------

export const researchQuestion =
  "Can one ordinary camera, small open AI models and careful wording give blind and low-vision people useful, trustworthy context about their surroundings: in real time, on hardware a student can afford, and without sending what they see to the cloud?";

/** What does each job, on the laptop and in the browser demo. */
export const systemParts = [
  {
    job: "Seeing",
    laptop: "YOLOE-26s open-vocabulary detector, about 160 everyday things, with tracking",
    browser: "The same detector, exported to ONNX with 16-bit weights",
  },
  {
    job: "How near",
    laptop: "Depth Anything V2 Small: relative depth, turned into “close” or “a bit farther”",
    browser: "The same depth model",
  },
  {
    job: "Listening",
    laptop: "Whisper small (faster-whisper), English and Hindi",
    browser: "Whisper base or tiny, English",
  },
  {
    job: "Conversation",
    laptop: "Gemma 3 4B on the laptop through Ollama (free); Claude optional",
    browser: "Gemma 3 1B on the graphics card (WebGPU); keyword answers otherwise",
  },
  {
    job: "Voice",
    laptop: "Kokoro (most natural) or Piper",
    browser: "Piper by default, Kokoro on powerful computers",
  },
  {
    job: "Warnings",
    laptop: "Fixed sentences from simple rules: never a language model",
    browser: "The same rules and the same recorded sentences",
  },
] as const;

/** Design decisions, each with the reason behind it. */
export const findings = [
  {
    title: "Warnings are rules, not AI.",
    text: "Something coming towards you, or an obstacle close ahead, is spoken at once in fixed words and interrupts everything else. A language model is too slow and too unpredictable for that job.",
  },
  {
    title: "Quiet unless it matters.",
    text: "Naming every chair in a busy room is tiring. Theia speaks unasked only for hazards, and describes things when you ask, or when you ask it to look out for something.",
  },
  {
    title: "Words, not numbers.",
    text: "A single camera can't measure distance reliably, so Theia says “close” or “a bit farther” and never gives metres, and it never says the way is safe.",
  },
  {
    title: "Taught by example.",
    text: "Small models learn tone far better from examples than from rules. About thirty short example conversations, shared by every brain, teach Theia to sound like a friend. Code still checks every answer and drops a sentence that breaks a rule.",
  },
  {
    title: "People, not identities.",
    text: "People are described by what they wear. There is no face recognition, and Theia never guesses anyone's gender, age or identity.",
  },
  {
    title: "Memory you control.",
    text: "On the laptop, Theia keeps a short text diary so it can follow up on yesterday. It stays on that laptop, holds no photos or audio, and can be erased by voice. The website never uses it.",
  },
] as const;

/** How the work is checked. */
export const evaluation = [
  "Automated tests for every stage: detection and tracking, warnings and their timing, voice, listening, conversation, memory, and the web demo.",
  "Every warning, description and example conversation is checked against the rules: no numbers or units, no promises of safety, no gendered words, at most three sentences.",
  "A two-day test conversation with the real language model scores each answer for rule breaks, long answers, formatting, machine-like phrases and repetition.",
  "Hazard warnings are checked to stay instant and to interrupt, whatever else Theia is doing.",
  "Through the laptop server (the /live page), one camera frame is analysed and answered in about fifty milliseconds.",
] as const;

export const limitations = [
  "Theia is an extra pair of eyes alongside a cane, not a mobility aid, and it never promises that a path is safe.",
  "Nearness from one camera is rough, and the detector only knows about 160 kinds of things.",
  "In the browser, the conversation model is small and only gets the detector's list, not the picture. Without WebGPU, Theia answers from keywords.",
  "No navigation or directions yet.",
  "Testing so far has been by the developer. A study with blind and low-vision people is still to come.",
] as const;

export const privacyPoints = [
  "The browser demo runs entirely on your device: camera frames and speech are never recorded, saved or uploaded.",
  "The laptop's free brain runs on the laptop, so nothing leaves it. With the optional Claude brain, the question, the photo and the diary are sent to Anthropic.",
  "Theia's diary is plain text on the user's own laptop, never committed, and the user can erase it by voice.",
] as const;
