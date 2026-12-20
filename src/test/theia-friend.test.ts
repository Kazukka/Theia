import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { Announcer } from "@/lib/theia-browser/announcer";
import { allowed } from "@/lib/theia-browser/brain";
import { EXAMPLES, exampleTurns, GUIDE, splitWatchTag } from "@/lib/theia-browser/style";
import type { Scene, SceneObject } from "@/lib/theia-browser/scene";

function obj(trackId: number, label: string, extra: Partial<SceneObject> = {}): SceneObject {
  return {
    trackId,
    label,
    confidence: 0.9,
    box: [0.4, 0.2, 0.6, 0.9],
    closeness: 0.3,
    position: "to your left",
    nearness: "a bit farther",
    approaching: false,
    appearance: null,
    ...extra,
  };
}
const scene = (...objects: SceneObject[]): Scene => ({ objects, updatedAt: 1 });
const first = <T>(options: T[]) => options[0]!;

// The same rules as device/tests/test_stage_b.py and test_stage_d_plus.py.
const BANNED =
  /\d|metre|meter|feet|\bsafe|all clear|path is clear|nothing ahead|don't worry|guarantee|#|confidence|\b(man|woman|boy|girl|male|female)\b/i;
const MACHINE = /as an ai|assist|great question|^sure\b|language model/i;
const SENTENCE = /[^.!?]+[.!?]+/g;

describe("Theia in the browser: a friend, not a narrator", () => {
  it("stays quiet about ordinary things by default, but still warns at once", () => {
    const a = new Announcer(first);
    const room = [
      obj(1, "chair"),
      obj(2, "table"),
      obj(3, "person", { appearance: "in a red top" }),
    ];
    for (let t = 0; t < 60; t += 0.5) expect(a.update(scene(...room), t)).toEqual([]);
    const pole = obj(4, "pole", { position: "ahead", nearness: "close", closeness: 0.9 });
    const said = a.update(scene(...room, pole), 61);
    expect(said).toHaveLength(1);
    expect(said[0]!.hazard).toBe(true);
  });

  it("describes new things when switched on, without listing what was already there", () => {
    const a = new Announcer(first);
    a.update(scene(obj(1, "chair")), 0);
    a.update(scene(obj(1, "chair")), 1);
    a.announceNew = true;
    expect(a.update(scene(obj(1, "chair")), 2)).toEqual([]);
    a.update(scene(obj(1, "chair"), obj(2, "door")), 3);
    const said = a.update(scene(obj(1, "chair"), obj(2, "door")), 4);
    expect(said.map((u) => u.text).join(" ")).toMatch(/door/);
  });

  it("has example conversations that follow every rule", () => {
    expect(EXAMPLES.length).toBeGreaterThanOrEqual(12);
    for (const [, , reply] of EXAMPLES) {
      const spoken = splitWatchTag(reply)[0];
      expect(spoken, reply).not.toMatch(BANNED);
      expect(spoken, reply).not.toMatch(MACHINE);
      expect(allowed(spoken), reply).toBe(true);
      expect((spoken.match(SENTENCE) ?? []).length, reply).toBeLessThanOrEqual(3);
    }
    const turns = exampleTurns();
    expect(turns).toHaveLength(2 * EXAMPLES.length + 4);
    expect(turns.filter((t, i) => t.role !== (i % 2 ? "assistant" : "user"))).toEqual([]);
    expect(GUIDE).toMatch(/\[watch: bus\]/);
  });

  it("copies every reply word for word from the laptop's examples", () => {
    // Long Python strings are split over lines ("..." "..."): join them first.
    const python = readFileSync("device/conversation/examples.py", "utf8").replace(
      /(["'])\s*\r?\n\s*\1/g,
      "",
    );
    for (const [said, , reply] of EXAMPLES) {
      expect(python, said).toContain(said);
      expect(python, reply).toContain(reply);
    }
  });

  it("takes the hidden watch tag out before speaking", () => {
    expect(splitWatchTag("Will do, I'll shout when I spot one. [watch: auto rickshaw]")).toEqual([
      "Will do, I'll shout when I spot one.",
      "auto rickshaw",
    ]);
    expect(splitWatchTag("Hello there.")).toEqual(["Hello there.", null]);
  });
});
