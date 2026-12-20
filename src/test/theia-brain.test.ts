import { describe, expect, it } from "vitest";
import { answer } from "@/lib/theia-browser/answers";
import { allowed, clean, contextMessage, sceneSummary } from "@/lib/theia-browser/brain";
import type { Scene, SceneObject } from "@/lib/theia-browser/scene";

function obj(label: string, extra: Partial<SceneObject> = {}): SceneObject {
  return {
    trackId: 1,
    label,
    confidence: 0.9,
    box: [0.4, 0.2, 0.6, 0.9],
    closeness: 0.8,
    position: "ahead",
    nearness: "close",
    approaching: false,
    appearance: null,
    ...extra,
  };
}
const scene = (...objects: SceneObject[]): Scene => ({ objects, updatedAt: 1 });
const labels = ["person", "chair", "door", "wall"];
const first = <T>(options: T[]) => options[0]!;

describe("Theia's brain in the browser", () => {
  it("tells the model what the detector sees, in words, without background", () => {
    const s = scene(
      obj("person", { appearance: "in a black top", approaching: true }),
      obj("chair", { position: "to your left", nearness: "a bit farther" }),
      obj("wall"),
    );
    expect(sceneSummary(s)).toBe(
      "someone in a black top (ahead of you, close, coming closer); a chair (on your left)",
    );
    expect(sceneSummary(scene())).toBe("nothing recognised");
    expect(contextMessage("hi", s, new Date(2026, 11, 20, 18, 5))).toMatch(
      /^\[Time: .*18:05\. Detector sees: someone in a black top .*\]\nhi$/,
    );
  });

  it("drops sentences that break Theia's rules", () => {
    expect(allowed("I'm doing well, thanks for asking.")).toBe(true);
    expect(allowed("There's a chair on your left, a bit farther away.")).toBe(true);
    expect(allowed("The door is about 3 metres ahead.")).toBe(false);
    expect(allowed("It's two steps away.")).toBe(false);
    expect(allowed("The path is clear, go ahead.")).toBe(false);
    expect(allowed("It's safe to walk forward.")).toBe(false);
    expect(allowed("A man in a black top is ahead.")).toBe(false);
    expect(allowed("She is smiling at you.")).toBe(false);
  });

  it("strips markdown and emoji before speaking", () => {
    expect(clean("**Hello** there 😊")).toBe("Hello there");
  });

  it("sends small talk to the brain but keeps exact answers about the scene", () => {
    const s = scene(obj("chair"));
    const ask = (q: string) => answer(q, s, new Date(), labels, first);
    expect(ask("Hi Theia, how are you?").chat).toBe(true);
    expect(ask("Tell me about your day").chat).toBe(true);
    expect(ask("Hello").chat).toBe(true);
    expect(ask("What's around me?").chat).toBeFalsy();
    expect(ask("Is the way clear?").chat).toBeFalsy();
    expect(ask("Where is the door?").chat).toBeFalsy();
    expect(ask("What time is it?").chat).toBeFalsy();
  });
});
