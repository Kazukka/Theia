import { describe, expect, it } from "vitest";
import { developmentPhases, INITIAL_VOICE_ENABLED, nextDemoStep } from "@/lib/theia-demo";

describe("Theia concept rules", () => {
  it("starts with optional voice off", () => {
    expect(INITIAL_VOICE_ENABLED).toBe(false);
  });
  it("marks the built stages as done and the rest as planned", () => {
    expect(
      developmentPhases.filter((phase) => phase.status === "done").map((phase) => phase.name),
    ).toEqual([
      "Camera capture",
      "Object detection",
      "Voice output",
      "Conversation",
      "Live web demo",
      "A friend: quiet, watchful, remembers",
    ]);
    expect(
      developmentPhases.filter((phase) => phase.status === "planned").map((phase) => phase.name),
    ).toEqual(["Voice navigation", "Wearable"]);
  });
  it("ends after the fourth simulated caption rather than looping", () => {
    expect(nextDemoStep(0)).toBe(1);
    expect(nextDemoStep(2)).toBe(3);
    expect(nextDemoStep(3)).toBe(null);
  });
});
