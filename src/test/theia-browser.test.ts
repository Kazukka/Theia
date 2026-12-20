import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { Announcer, ViewMonitor } from "@/lib/theia-browser/announcer";
import { answer, thingAskedAbout } from "@/lib/theia-browser/answers";
import { clothing, colourName, toHsv } from "@/lib/theia-browser/appearance";
import {
  ANNOUNCE_GAP_S,
  CLOSE_REPEAT_S,
  HAZARD_COOLDOWN_S,
  VIEW_PROBLEM_S,
} from "@/lib/theia-browser/config";
import { resample } from "@/lib/theia-browser/microphone";
import * as persona from "@/lib/theia-browser/persona";
import { World, type Scene, type SceneObject } from "@/lib/theia-browser/scene";
import { BACKGROUND, MOVERS, OBSTACLES, PEOPLE } from "@/lib/theia-browser/vocabulary";

const publicFile = (name: string) =>
  readFileSync(path.resolve(__dirname, "../../public", name), "utf-8");
const manifests: Record<string, Record<string, string>> = {
  piper: JSON.parse(publicFile("voice/piper/manifest.json")),
  kokoro: JSON.parse(publicFile("voice/kokoro/manifest.json")),
};
const labels: string[] = JSON.parse(publicFile("models/theia-labels.json"));
const first = <T>(options: T[]) => options[0]!;

function obj(
  trackId: number,
  label = "chair",
  position: SceneObject["position"] = "to your left",
  extra: Partial<SceneObject> = {},
): SceneObject {
  return {
    trackId,
    label,
    confidence: 0.9,
    box: [0, 0, 0.1, 0.1],
    closeness: 0.3,
    position,
    nearness: "a bit farther",
    approaching: false,
    appearance: null,
    ...extra,
  };
}
const scene = (...objects: SceneObject[]): Scene => ({ objects, updatedAt: 0 });

// The same rules device/tests/test_stage_b.py checks for the desktop app.
const BANNED =
  /\d|metre|meter|feet|\bsafe\b|all clear|nothing ahead|\b(man|woman|boy|girl|male|female|he|she)\b/i;

describe("Theia in the browser: persona", () => {
  it("has a recorded clip in both voices for every warning, worded exactly like the desktop app", () => {
    for (const phrase of [
      ...persona.fixedPhrases(),
      ...persona.WEB_GREETINGS,
      persona.WEB_GOODBYE,
      persona.DIDNT_CATCH,
    ]) {
      for (const [voice, manifest] of Object.entries(manifests))
        expect(manifest, `${voice}: ${phrase}`).toHaveProperty([phrase]);
    }
  });

  it("knows every group's names in the detector's vocabulary", () => {
    for (const group of [BACKGROUND, MOVERS, OBSTACLES, PEOPLE]) {
      for (const label of group) expect(labels).toContain(label);
    }
  });

  it("speaks naturally, without numbers, safety promises or guesses about people", () => {
    const sentences = [
      ...persona.fixedPhrases(),
      persona.describeNew(
        [
          { label: "chair", position: "to your left" },
          { label: "person", position: "ahead" },
          { label: "person", position: "ahead" },
        ],
        first,
      ),
      persona.describeNew([{ label: "umbrella", position: "to your right" }], first),
      persona.describeScene([
        { label: "bus", position: "ahead" },
        { label: "bus", position: "ahead" },
      ]),
      persona.describePeople([{ label: "person", position: "ahead", appearance: "in a red top" }]),
    ];
    for (const s of sentences) {
      expect(s, s).not.toMatch(BANNED);
      expect(s[0], s).toBe(s[0]!.toUpperCase());
      expect(s, s).toMatch(/[.?]$/);
    }
  });

  it("matches the desktop app's examples", () => {
    const text = persona.describeNew(
      [
        { label: "chair", position: "to your left" },
        { label: "person", position: "ahead" },
        { label: "person", position: "ahead" },
      ],
      first,
    );
    expect(text).toContain("a chair on your left");
    expect(text).toContain("two people ahead of you");
    expect(persona.hazardApproaching("person", "ahead")).toBe(
      "Careful, someone's coming towards you, ahead of you.",
    );
    expect(persona.noun("umbrella")).toBe("an umbrella");
    expect(persona.noun("bus", 2)).toBe("two buses");
    expect(persona.hazardCloseAhead("stairs")).toBe(
      "Careful, there are some stairs close in front of you.",
    );
    expect(
      persona.describeNew(
        [{ label: "person", position: "ahead", appearance: "in a red top" }],
        first,
      ),
    ).toBe("Someone in a red top has come into view ahead of you.");
    expect(persona.timeOfDay(new Date(2026, 0, 1, 21, 18))).toBe(
      "It's about twenty past nine in the evening.",
    );
  });
});

describe("Theia in the browser: what to say and when", () => {
  it("announces each thing once, keeps cooldowns and gaps", () => {
    const a = new Announcer(first, true);
    const chair = obj(1);
    expect(a.update(scene(chair), 0)).toEqual([]); // not confirmed yet
    expect(a.update(scene(chair), 1)).toHaveLength(1);
    expect(a.update(scene(chair), 5)).toEqual([]);
    a.update(scene(chair, obj(2)), 6);
    expect(a.update(scene(chair, obj(2)), 7)).toEqual([]); // same kind, just mentioned
    const someone = obj(3, "person", "ahead");
    a.update(scene(chair, someone), 7);
    const said = a.update(scene(chair, someone), 8);
    expect(said[0]?.text.toLowerCase()).toContain("someone");

    const b = new Announcer(first, true);
    b.update(scene(obj(10)), 0);
    expect(b.update(scene(obj(10)), 1)).toHaveLength(1);
    const p = obj(11, "person", "ahead");
    b.update(scene(obj(10), p), 1.1);
    expect(b.update(scene(obj(10), p), 2)).toEqual([]);
    expect(b.update(scene(obj(10), p), 1 + ANNOUNCE_GAP_S)).toHaveLength(1);
  });

  it("warns first about what is coming, then what is close ahead, with cooldowns", () => {
    const a = new Announcer(first, true);
    const near = obj(5, "chair", "ahead", { nearness: "close", closeness: 0.9 });
    const coming = obj(6, "person", "to your right", { approaching: true, closeness: 0.5 });
    let said = a.update(scene(near, coming), 0);
    expect(said[0]?.hazard).toBe(true);
    expect(said[0]?.text).toContain("coming towards you");
    said = a.update(scene(near, coming), 0.1);
    expect(said[0]?.text).toContain("close in front of you");
    expect(a.update(scene(near, coming), 1)).toEqual([]);
    expect(a.update(scene(near, coming), HAZARD_COOLDOWN_S + 0.1)[0]?.hazard).toBe(true);

    // Someone standing still in front, re-found with new ids: not repeated until CLOSE_REPEAT_S.
    const d = new Announcer(first, true);
    expect(d.update(scene(obj(20, "person", "ahead", { nearness: "close" })), 0)[0]?.hazard).toBe(
      true,
    );
    for (const [i, t] of [7, 14, 21].entries()) {
      expect(
        d
          .update(scene(obj(21 + i, "person", "ahead", { nearness: "close" })), t)
          .some((u) => u.hazard),
      ).toBe(false);
    }
    expect(
      d.update(scene(obj(30, "person", "ahead", { nearness: "close" })), CLOSE_REPEAT_S + 1)[0]
        ?.hazard,
    ).toBe(true);

    // A cup close ahead isn't a hazard; a chair can't come towards you.
    const b = new Announcer(first, true);
    const cup = obj(7, "cup", "ahead", { nearness: "close" });
    const chair = obj(8, "chair", "to your left", { approaching: true });
    expect(b.update(scene(cup, chair), 0).some((u) => u.hazard)).toBe(false);
  });

  it("says when it can't see, once, and when it can again", () => {
    const v = new ViewMonitor();
    expect(v.update("dark", 0)).toBeNull();
    expect(v.update("ok", 0.5)).toBeNull();
    expect(v.update("dark", 1)).toBeNull();
    expect(v.update("dark", 1 + VIEW_PROBLEM_S)).toBe(persona.TOO_DARK);
    expect(v.canSee).toBe(false);
    expect(v.update("dark", 10)).toBeNull();
    v.update("ok", 11);
    expect(v.update("ok", 11 + VIEW_PROBLEM_S)).toBe(persona.VIEW_OK);
  });
});

describe("Theia in the browser: tracking", () => {
  it("keeps an id across frames, splits by thirds and notices something approaching", () => {
    const w = new World();
    const det = (box: [number, number, number, number]) => ({
      label: "person",
      confidence: 0.9,
      box,
      closeness: null,
      appearance: null,
    });
    const a = w.update([det([0.4, 0.4, 0.5, 0.6])], 0).objects[0]!;
    expect(a.position).toBe("ahead");
    expect(a.nearness).toBe("a bit farther");
    const b = w.update([det([0.39, 0.38, 0.52, 0.64])], 0.3).objects[0]!;
    expect(b.trackId).toBe(a.trackId);
    const c = w.update([det([0.36, 0.33, 0.56, 0.72])], 0.8).objects[0]!;
    expect(c.trackId).toBe(a.trackId);
    expect(c.approaching).toBe(true);
    expect(w.update([det([0.0, 0.0, 0.2, 0.9])], 1).objects[0]!.position).toBe("to your left");
  });
});

describe("Theia in the browser: answers", () => {
  const now = new Date(2026, 0, 1, 9, 30);
  const busy = scene(
    obj(1, "chair", "ahead", { nearness: "close", closeness: 0.9 }),
    obj(2, "person", "to your left", { appearance: "in a blue top" }),
    obj(3, "door", "to your right"),
  );

  it("answers the common questions from what it can see", () => {
    expect(answer("What's around me?", busy, now, labels).text).toBe(
      "Right now I can see someone in a blue top on your left, a chair ahead of you and a door on your right.",
    );
    expect(answer("Where is the door?", busy, now, labels).text).toBe(
      "There's a door on your right, a bit farther away.",
    );
    expect(answer("Is the way clear?", busy, now, labels).text).toBe(
      "Careful, there's a chair close in front of you.",
    );
    expect(answer("What is that person wearing?", busy, now, labels).text).toBe(
      "Someone in a blue top on your left.",
    );
    expect(answer("what's on my left", busy, now, labels).text).toBe(
      "On your left, I can see someone in a blue top.",
    );
    expect(answer("How far is the nearest thing?", busy, now, labels).text).toContain(
      "a chair ahead of you, and it's close",
    );
    expect(answer("What time is it?", busy, now, labels).text).toBe(
      "It's half past nine in the morning.",
    );
    expect(answer("How many people are here?", busy, now, labels).text).toBe("I can see someone.");
  });

  it("keeps looking for something it can't see yet", () => {
    const reply = answer("Can you find the stairs?", busy, now, labels);
    expect(reply.text).toBe(
      "I can't see any stairs right now. Turn slowly and I'll tell you as soon as I spot them.",
    );
    expect(reply.watchFor).toBe("stairs");
    expect(thingAskedAbout("where's the glass door", labels)).toBe("glass door");
    expect(thingAskedAbout("find my mobile", labels)).toBe("phone");
  });

  it("never promises the way is safe", () => {
    const empty = scene();
    const ahead = scene(obj(1, "tree", "ahead"));
    for (const s of [empty, ahead]) {
      const text = answer("Is it safe to walk?", s, now, labels).text;
      expect(text).not.toMatch(/\bit's safe|all clear|nothing ahead/i);
    }
    expect(answer("", busy, now, labels).text).toBe(persona.DIDNT_CATCH);
  });
});

describe("Theia in the browser: helpers", () => {
  it("names clothing colours like the desktop app", () => {
    expect(colourName(...toHsv(200, 20, 20))).toBe("red");
    expect(colourName(...toHsv(20, 40, 200))).toBe("blue");
    expect(colourName(...toHsv(10, 10, 10))).toBe("black");
    const width = 100;
    const height = 300;
    const data = new Uint8ClampedArray(width * height * 4);
    for (let i = 0; i < width * height; i++) {
      const top = Math.floor(i / width) < height / 2;
      data.set(top ? [200, 20, 20, 255] : [20, 40, 200, 255], i * 4);
    }
    expect(clothing({ data, width, height }, [0, 0, width, height])).toBe(
      "in a red top and blue trousers",
    );
  });

  it("turns 48 kHz microphone audio into 16 kHz", () => {
    expect(resample(new Float32Array(48000).fill(0.5), 48000, 16000)).toHaveLength(16000);
    expect(resample(new Float32Array(44100), 44100, 16000).length).toBe(16000);
  });
});
