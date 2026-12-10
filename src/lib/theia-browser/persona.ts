/**
 * How Theia talks, ported from device/persona/persona.py so the browser and
 * the laptop sound the same. Warnings must match the Python wording exactly:
 * they are played from clips recorded by tools/web-demo/make_assets.py (a
 * test checks every one has a clip).
 *
 * Rules: natural sentences; no numbers or units (never a distance); never
 * promise safety; describe people by clothes only, never gender, age or
 * identity; wit only in small talk, never in warnings.
 */

import { MOVERS, OBSTACLES } from "./vocabulary";

export type Position = "to your left" | "ahead" | "to your right";
export type Item = { label: string; position: Position; appearance?: string | null };

const SPECIAL_NOUNS: Record<string, [string, string]> = {
  person: ["someone", "people"],
  child: ["a child", "children"],
  stairs: ["some stairs", "stairs"],
  keys: ["some keys", "keys"],
  glasses: ["a pair of glasses", "pairs of glasses"],
  sunglasses: ["a pair of sunglasses", "pairs of sunglasses"],
  headphones: ["a pair of headphones", "pairs of headphones"],
  earphones: ["a pair of earphones", "pairs of earphones"],
  food: ["some food", "some food"],
  fruit: ["some fruit", "some fruit"],
  bread: ["some bread", "some bread"],
  paper: ["some paper", "some paper"],
  medicine: ["some medicine", "some medicine"],
  "computer mouse": ["a mouse", "mice"],
  television: ["a TV", "TVs"],
  "cable on floor": ["a cable on the floor", "cables on the floor"],
  crosswalk: ["a zebra crossing", "zebra crossings"],
  "trash can": ["a bin", "bins"],
  knife: ["a knife", "knives"],
  shelf: ["a shelf", "shelves"],
  glass: ["a glass", "glasses"],
};
const PLURAL_ONLY = new Set(["stairs", "keys"]);

export const PLACES: Record<Position, string> = {
  "to your left": "on your left",
  ahead: "ahead of you",
  "to your right": "on your right",
};

const COUNT_WORDS: Record<number, string> = { 2: "two", 3: "three", 4: "four" };

type Pick = <T>(options: T[]) => T;
export const randomPick: Pick = (options) => options[Math.floor(Math.random() * options.length)]!;

function plural(word: string): string {
  if (/(s|x|ch|sh)$/.test(word)) return word + "es";
  if (word.endsWith("y") && !"aeiou".includes(word.charAt(word.length - 2)))
    return word.slice(0, -1) + "ies";
  return word + "s";
}

export function noun(label: string, count = 1): string {
  let one: string;
  let many: string;
  const special = SPECIAL_NOUNS[label];
  if (special) {
    [one, many] = special;
  } else {
    one = ("aeiou".includes(label.charAt(0)) ? "an " : "a ") + label;
    many = plural(label);
  }
  if (count === 1) return one;
  if (many.startsWith("some ")) return many;
  return `${COUNT_WORDS[count] ?? "several"} ${many}`;
}

export function isPlural(label: string, count = 1): boolean {
  return count > 1 || PLURAL_ONLY.has(label);
}

export function join(parts: string[]): string {
  if (parts.length <= 1) return parts[0] ?? "";
  return parts.slice(0, -1).join(", ") + " and " + parts[parts.length - 1];
}

export function capitalise(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

// ---------------- Greetings ----------------

export const WEB_GREETINGS = [
  "Hello, I'm Theia. Point your camera around and I'll tell you what I notice. " +
    "Hold the talk button whenever you want to ask me something.",
  "Hi there, I'm Theia. I'll describe what your camera sees and warn you if something's close. " +
    "Hold the talk button to ask me anything.",
];
export const WEB_GOODBYE = "Bye for now. Take care.";

// ---------------- Describing new objects ----------------

const SCENE_TEMPLATES = ["{there} {things}.", "I can see {things}.", "I spot {things}."];
const ARRIVAL_TEMPLATES = [
  "{Thing} {have} come into view {place}.",
  "{Thing} just appeared {place}.",
  "Now there {be} {thing} {place}.",
];

function fill(template: string, values: Record<string, string>): string {
  return template.replace(/\{(\w+)\}/g, (_, key: string) => values[key] ?? "");
}

export function describeNew(items: Item[], pick: Pick = randomPick): string {
  const only = items.length === 1 ? items[0] : undefined;
  if (only) {
    const { label, position, appearance } = only;
    const thing = noun(label) + (appearance ? ` ${appearance}` : "");
    const many = isPlural(label);
    return fill(pick(ARRIVAL_TEMPLATES), {
      Thing: capitalise(thing),
      thing,
      place: PLACES[position],
      have: many ? "have" : "has",
      be: many ? "are" : "is",
    });
  }
  const [things, firstPlural] = group(items);
  return fill(pick(SCENE_TEMPLATES), { there: firstPlural ? "There are" : "There's", things });
}

/** "two people ahead of you and a chair on your left", and whether the first thing is plural. */
export function group(items: Item[]): [string, boolean] {
  const groups: string[] = [];
  let firstPlural: boolean | null = null;
  for (const position of Object.keys(PLACES) as Position[]) {
    const here = items.filter((i) => i.position === position);
    if (here.length === 0) continue;
    const counts = new Map<string, number>();
    const looks = new Map<string, string | null | undefined>();
    for (const { label, appearance } of here) {
      counts.set(label, (counts.get(label) ?? 0) + 1);
      looks.set(label, appearance);
    }
    const parts: string[] = [];
    for (const [label, count] of counts) {
      let part = noun(label, count);
      if (count === 1 && looks.get(label)) part += ` ${looks.get(label)}`;
      parts.push(part);
      if (firstPlural === null) firstPlural = isPlural(label, count);
    }
    groups.push(join(parts) + " " + PLACES[position]);
  }
  return [join(groups), Boolean(firstPlural)];
}

// ---------------- Answers ----------------

export const NOTHING_RECOGNISED =
  "I can't see anything I recognise right now. That doesn't mean the way is clear, so please take care.";
export const NOBODY_VISIBLE = "I can't see anyone right now.";
export const DIDNT_CATCH = "Sorry, I didn't catch that. Hold the talk button while you speak.";

export function describeScene(items: Item[]): string {
  if (items.length === 0) return NOTHING_RECOGNISED;
  return `Right now I can see ${group(items)[0]}.`;
}

export function describePeople(items: Item[]): string {
  if (items.length === 0) return NOBODY_VISIBLE;
  const parts = items.map(
    ({ label, position, appearance }) =>
      `${noun(label)}${appearance ? ` ${appearance}` : ""} ${PLACES[position]}`,
  );
  let sentence = capitalise(join(parts)) + ".";
  if (!items.some((i) => i.appearance)) sentence += " I can't make out their clothes clearly.";
  return sentence;
}

function partOfDay(hour: number): "morning" | "afternoon" | "evening" | "night" {
  if (hour >= 5 && hour < 12) return "morning";
  if (hour >= 12 && hour < 17) return "afternoon";
  if (hour >= 17 && hour < 22) return "evening";
  return "night";
}

const HOUR_WORDS = [
  "twelve",
  "one",
  "two",
  "three",
  "four",
  "five",
  "six",
  "seven",
  "eight",
  "nine",
  "ten",
  "eleven",
];
const MINUTE_WORDS: Record<number, string> = {
  5: "five past",
  10: "ten past",
  15: "quarter past",
  20: "twenty past",
  25: "twenty-five past",
  30: "half past",
  35: "twenty-five to",
  40: "twenty to",
  45: "quarter to",
  50: "ten to",
  55: "five to",
};

/** "It's about twenty past nine in the evening." */
export function timeOfDay(now: Date): string {
  let minutes = Math.round(now.getMinutes() / 5) * 5;
  const hour = now.getHours() + (minutes > 30 ? 1 : 0);
  minutes %= 60;
  const word = HOUR_WORDS[hour % 12];
  const clock = minutes === 0 ? `${word} o'clock` : `${MINUTE_WORDS[minutes]} ${word}`;
  const part = {
    morning: "in the morning",
    afternoon: "in the afternoon",
    evening: "in the evening",
    night: "at night",
  }[partOfDay(hour % 24)];
  const about = now.getMinutes() % 5 === 0 ? "" : "about ";
  if (minutes === 0 && hour % 12 === 0)
    return `It's ${about}${hour % 24 === 0 ? "midnight" : "midday"}.`;
  return `It's ${about}${clock} ${part}.`;
}

// ---------------- Warnings (fixed wording, no wit) ----------------

export function hazardApproaching(label: string, position: Position): string {
  const thing = noun(label);
  const subject = thing === "someone" ? "someone's" : `${thing} ${isPlural(label) ? "are" : "is"}`;
  return `Careful, ${subject} coming towards you, ${PLACES[position]}.`;
}

export function hazardCloseAhead(label: string): string {
  return `Careful, ${isPlural(label) ? "there are" : "there's"} ${noun(label)} close in front of you.`;
}

export const CAMERA_UNAVAILABLE =
  "I can't open the camera, so I can't see anything. Please don't rely on me right now.";
export const CAMERA_LOST =
  "I've lost the camera, so I can't see right now. Please don't rely on me until I say I'm back.";
export const CAMERA_BACK = "The camera's back. I can see again.";
export const CAMERA_GAVE_UP =
  "I still can't reach the camera, so I'm stopping. Please don't rely on me.";
export const TOO_DARK = "It's too dark for me to see. I can't tell what's around you.";
export const BLOCKED = "Something seems to be covering my camera. I can't see what's around you.";
export const VIEW_OK = "That's better. I can see again.";

export const VIEW_MESSAGES = [
  CAMERA_UNAVAILABLE,
  CAMERA_LOST,
  CAMERA_BACK,
  CAMERA_GAVE_UP,
  TOO_DARK,
  BLOCKED,
  VIEW_OK,
];

/** Every warning, so each can be played from a pre-recorded clip. */
export function fixedPhrases(): string[] {
  const phrases = [...VIEW_MESSAGES];
  for (const label of [...OBSTACLES].sort()) phrases.push(hazardCloseAhead(label));
  for (const label of [...MOVERS].sort()) {
    for (const position of Object.keys(PLACES) as Position[]) {
      phrases.push(hazardApproaching(label, position));
    }
  }
  return phrases;
}
