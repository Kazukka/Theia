import { describe, expect, it } from "vitest";
import { developmentPhases, INITIAL_VOICE_ENABLED, nextDemoStep } from "@/lib/theia-demo";

describe("Theia concept rules", () => {
  it("starts with optional voice off", () => {
    expect(INITIAL_VOICE_ENABLED).toBe(false);
  });
  it("marks only camera capture as done", () => {
    expect(developmentPhases.filter((phase) => phase.status === "done").map((phase) => phase.name)).toEqual(["Camera capture"]);
    expect(developmentPhases.slice(1).every((phase) => phase.status === "planned")).toBe(true);
  });
  it("ends after the fourth simulated caption rather than looping", () => {
    expect(nextDemoStep(0)).toBe(1);
    expect(nextDemoStep(2)).toBe(3);
    expect(nextDemoStep(3)).toBe(null);
  });
});