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
  { name: "Voice navigation", status: "planned" },
  { name: "Wearable", status: "planned" },
] as const;