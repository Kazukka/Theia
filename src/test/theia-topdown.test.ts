import { describe, expect, it } from "vitest";
import {
  GREEN,
  ORANGE,
  RED,
  closenessOrGuess,
  fanGeometry,
  mapPoint,
  offsetOf,
  urgencyColour,
} from "@/lib/theia-browser/topdown";

describe("top view", () => {
  const W = 300;
  const H = 400;

  it("puts straight-ahead objects on the centre line, nearer ones lower", () => {
    const near = mapPoint(0, 1, W, H);
    const far = mapPoint(0, 0, W, H);
    expect(near.x).toBeCloseTo(W / 2);
    expect(far.x).toBeCloseTo(W / 2);
    expect(near.y).toBeGreaterThan(far.y);
    expect(near.y).toBeLessThan(fanGeometry(W, H).user.y);
  });

  it("keeps left on the left and right on the right, inside the panel", () => {
    const left = mapPoint(-1, 0, W, H);
    const right = mapPoint(1, 0, W, H);
    expect(left.x).toBeLessThan(W / 2);
    expect(right.x).toBeGreaterThan(W / 2);
    for (const p of [left, right]) {
      expect(p.x).toBeGreaterThanOrEqual(0);
      expect(p.x).toBeLessThanOrEqual(W);
      expect(p.y).toBeGreaterThanOrEqual(0);
    }
  });

  it("uses the laptop's colours", () => {
    expect(urgencyColour({ approaching: true, nearness: "close" })).toBe(RED);
    expect(urgencyColour({ approaching: false, nearness: "close" })).toBe(ORANGE);
    expect(urgencyColour({ approaching: false, nearness: "a bit farther" })).toBe(GREEN);
  });

  it("guesses closeness from box height when depth is missing", () => {
    expect(closenessOrGuess({ closeness: 0.3, box: [0, 0, 1, 1] })).toBe(0.3);
    expect(closenessOrGuess({ closeness: null, box: [0, 0.5, 1, 0.75] })).toBeCloseTo(0.5);
    expect(closenessOrGuess({ closeness: null, box: [0, 0, 1, 1] })).toBe(1);
    expect(offsetOf({ box: [0, 0, 0.2, 1] })).toBeCloseTo(-0.8);
  });
});
