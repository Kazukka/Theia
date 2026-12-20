/**
 * Theia's answers in the browser demo. Everything runs on the visitor's
 * device: no language model, no server. It grows device/conversation/local.py
 * (what's around, who's here, the time) with the questions people ask most
 * while walking: what's ahead, is the way clear, how close is it, where is
 * the door, and a little small talk.
 *
 * Never promises safety and never states a distance.
 */

import * as persona from "./persona";
import type { Item } from "./persona";
import type { Scene, SceneObject } from "./scene";
import { BACKGROUND, OBSTACLES, PEOPLE } from "./vocabulary";

export interface Reply {
  text: string;
  /** Keep looking for this and say when it shows up ("find the door"). */
  watchFor?: string;
  /**
   * Small talk, or a question the keywords don't cover: the language model
   * (brain.worker.ts) answers instead when it's loaded. Questions about the
   * scene, the way ahead and the time keep these exact answers.
   */
  chat?: boolean;
}

// Words people use for things in the vocabulary.
const SYNONYMS: Record<string, string> = {
  kid: "child",
  kids: "child",
  children: "child",
  couch: "sofa",
  tv: "television",
  mobile: "phone",
  cellphone: "phone",
  "cell phone": "phone",
  smartphone: "phone",
  staircase: "stairs",
  stair: "stairs",
  steps: "stairs",
  lift: "elevator",
  bin: "trash can",
  garbage: "trash can",
  mouse: "computer mouse",
  zebra: "crosswalk",
  "zebra crossing": "crosswalk",
  auto: "auto rickshaw",
  rickshaw: "auto rickshaw",
  bike: "bicycle",
  cycle: "bicycle",
  motorbike: "motorcycle",
  specs: "glasses",
  spectacles: "glasses",
  fridge: "refrigerator",
  almirah: "wardrobe",
  purse: "handbag",
  plant: "potted plant",
  "dust bin": "dustbin",
  tap: "sink",
  washroom: "toilet",
  bathroom: "toilet",
  post: "pole",
  entrance: "door",
  exit: "door",
};

/**
 * Does the text contain one of the words? English words match at the start of
 * a word ("wear" matches "wearing"), or as whole words when `whole` is set
 * ("hi" must not match "his"); Hindi words match anywhere.
 */
function has(text: string, words: readonly string[], whole = false): boolean {
  return words.some((w) => {
    if (!/^[a-z' ]+$/.test(w)) return text.includes(w);
    return new RegExp(`(^|[^a-z])${w}${whole ? "([^a-z]|$)" : ""}`).test(text);
  });
}

const ASK_BYE = ["bye", "goodbye", "good night", "see you", "stop theia"];
const ASK_THANKS = ["thank", "thanks", "shukriya", "धन्यवाद", "शुक्रिया"];
const ASK_HELLO = [
  "hi",
  "hello",
  "hey",
  "namaste",
  "नमस्ते",
  "good morning",
  "good afternoon",
  "good evening",
];
const ASK_HOW_ARE_YOU = ["how are you", "how's it going", "how are things", "कैसी हो", "कैसे हो"];
const ASK_WHO_ARE_YOU = ["who are you", "your name", "what are you", "तुम कौन", "आप कौन"];
const ASK_ABILITIES = [
  "what can you do",
  "help me",
  "how do you work",
  "what do you do",
  "how does this work",
];
const ASK_JOKE = ["joke", "funny", "make me laugh"];
const ASK_TIME = ["time", "clock", "समय", "टाइम", "बज"];
const ASK_COUNT = ["how many"];
const ASK_PEOPLE = [
  "wear",
  "dress",
  "cloth",
  "colour",
  "color",
  "who",
  "anyone",
  "anybody",
  "someone",
  "somebody",
  "people",
  "person",
  "कौन",
  "कपड़े",
  "पहन",
];
const ASK_PATH = [
  "clear",
  "safe",
  "walk",
  "go straight",
  "path",
  "my way",
  "obstacle",
  "in front of me",
  "move forward",
  "keep going",
  "रास्ता",
];
const ASK_NEAR = [
  "how far",
  "how close",
  "distance",
  "nearest",
  "closest",
  "near me",
  "close to me",
  "दूर",
  "पास",
];
const ASK_FIND = [
  "where",
  "find",
  "is there",
  "are there",
  "do you see",
  "can you see",
  "look for",
  "search",
  "कहाँ",
  "कहां",
];
const ASK_SCENE = [
  "around",
  "see",
  "front",
  "describe",
  "look",
  "there",
  "surround",
  "what's here",
  "what is here",
  "सामने",
  "आसपास",
  "दिख",
];
const ASK_LEFT = ["my left", "the left", "left side", "your left", "बाएं", "बाईं"];
const ASK_RIGHT = ["my right", "the right", "right side", "your right", "दाएं", "दाईं"];
const ASK_AHEAD = ["ahead", "in front", "straight"];

const JOKES = [
  "Why did the scarecrow win an award? Because he was outstanding in his field.",
  "I told my camera a joke once. It didn't get the picture.",
  "Why don't skeletons fight each other? They don't have the guts.",
  "What do you call a fake noodle? An impasta.",
];

const items = (objects: SceneObject[]): Item[] =>
  objects.map((o) => ({ label: o.label, position: o.position, appearance: o.appearance }));

/** The vocabulary word the question is about, if any (longest match wins: "glass door" over "door"). */
export function thingAskedAbout(text: string, labels: string[]): string | null {
  const words = [...labels, ...Object.keys(SYNONYMS)].sort((a, b) => b.length - a.length);
  for (const word of words) {
    const pattern = new RegExp(`(^|[^a-z])${word.replace(/ /g, "\\s+")}(e?s)?([^a-z]|$)`);
    if (pattern.test(text)) return SYNONYMS[word] ?? word;
  }
  return null;
}

/** "a door", but "any stairs" rather than "some stairs". */
function notOne(label: string): string {
  const one = persona.noun(label);
  return one.startsWith("some ") ? `any ${one.slice(5)}` : one;
}

function where(o: SceneObject): string {
  return `${persona.PLACES[o.position]}${o.nearness === "close" ? ", and it's close" : ", a bit farther away"}`;
}

export function answer(
  question: string,
  scene: Scene,
  now: Date,
  labels: string[],
  pick = persona.randomPick,
): Reply {
  const text = question.toLowerCase().replace(/[’']/g, "'").trim();
  if (!text.replace(/[^\p{L}]/gu, "")) return { text: persona.DIDNT_CATCH };

  const visible = scene.objects.filter((o) => !BACKGROUND.has(o.label));
  const people = visible.filter((o) => PEOPLE.has(o.label));

  if (has(text, ASK_BYE)) return { text: persona.WEB_GOODBYE };
  if (has(text, ASK_THANKS))
    return {
      chat: true,
      text: pick([
        "Any time.",
        "You're welcome. I'm right here.",
        "Happy to help.",
        "Of course. That's what I'm here for.",
      ]),
    };
  if (has(text, ASK_HOW_ARE_YOU))
    return {
      chat: true,
      text: pick([
        "I'm good, thanks for asking. Eyes wide open.",
        "Doing well, and ready when you are.",
        "Pretty good. Looking around with you is the best part of my day.",
      ]),
    };
  if (has(text, ASK_WHO_ARE_YOU))
    return {
      chat: true,
      text: "I'm Theia, your visual companion. I look through your camera, tell you what I notice, and warn you when something's close. Right now I'm running entirely in your browser.",
    };
  if (has(text, ASK_ABILITIES))
    return {
      chat: true,
      text: "Point your camera around and I'll tell you what I notice. You can ask me what's around you, what's ahead, how close something is, where the door is, who's here and what they're wearing, or the time. If something comes towards you, I'll warn you straight away.",
    };
  if (has(text, ASK_JOKE)) return { chat: true, text: pick(JOKES) };
  if (has(text, ASK_TIME)) return { text: persona.timeOfDay(now) };

  const thing = thingAskedAbout(text, labels);

  if (has(text, ASK_COUNT)) {
    const label = thing ?? "person";
    const n = visible.filter((o) => o.label === label).length;
    if (n === 0)
      return {
        text: `I can't see any ${persona.noun(label, 2).replace(/^(two|several) /, "")} right now.`,
      };
    return { text: `I can see ${persona.noun(label, n)}.` };
  }

  if (thing && !PEOPLE.has(thing) && (has(text, ASK_FIND) || text.split(/\s+/).length <= 3)) {
    const found = scene.objects.filter((o) => o.label === thing);
    if (found.length === 0)
      return {
        text: `I can't see ${notOne(thing)} right now. Turn slowly and I'll tell you as soon as I spot ${persona.isPlural(thing) ? "them" : "one"}.`,
        watchFor: thing,
      };
    if (found.length === 1) {
      const there = persona.isPlural(thing) ? "There are" : "There's";
      return { text: `${there} ${persona.noun(thing)} ${where(found[0]!)}.` };
    }
    const spots = found.map((o) => persona.PLACES[o.position]);
    return {
      text: `I can see ${persona.noun(thing, found.length)}: ${persona.join([...new Set(spots)])}.`,
    };
  }

  if (has(text, ASK_PEOPLE)) return { text: persona.describePeople(items(people)) };

  if (has(text, ASK_PATH)) {
    const blocking = scene.objects.filter(
      (o) => o.position === "ahead" && o.nearness === "close" && OBSTACLES.has(o.label),
    );
    if (blocking.length) {
      const names = persona.join([...new Set(blocking.map((o) => persona.noun(o.label)))]);
      return { text: `Careful, there's ${names} close in front of you.` };
    }
    const ahead = visible.filter((o) => o.position === "ahead");
    if (ahead.length) {
      return {
        text: `Ahead of you I can see ${persona.group(items(ahead))[0].replace(/ ahead of you$/, "")}, a bit farther away. Nothing I recognise is close in front of you, but I can miss things, so keep your cane moving.`,
      };
    }
    return { text: persona.NOTHING_RECOGNISED };
  }

  if (has(text, ASK_NEAR)) {
    if (!visible.length) return { text: persona.NOTHING_RECOGNISED };
    const nearest = [...visible].sort((a, b) => {
      const close = Number(b.nearness === "close") - Number(a.nearness === "close");
      if (close) return close;
      return (b.closeness ?? 0) - (a.closeness ?? 0) || b.box[3] - b.box[1] - (a.box[3] - a.box[1]);
    })[0]!;
    return {
      text: `The nearest thing I can see is ${persona.noun(nearest.label)} ${where(nearest)}. I can't measure exact distances, so please take care.`,
    };
  }

  for (const [words, place] of [
    [ASK_LEFT, "to your left"],
    [ASK_RIGHT, "to your right"],
    [ASK_AHEAD, "ahead"],
  ] as const) {
    if (!has(text, words)) continue;
    const here = visible.filter((o) => o.position === place);
    if (!here.length) return { text: `I can't see anything I recognise ${persona.PLACES[place]}.` };
    return {
      text: `${persona.capitalise(persona.PLACES[place])}, I can see ${persona.group(items(here))[0].replace(` ${persona.PLACES[place]}`, "")}.`,
    };
  }

  if (has(text, ASK_SCENE)) return { text: persona.describeScene(items(visible)) };

  if (has(text, ASK_HELLO, true))
    return {
      chat: true,
      text: pick([
        "Hi! I'm here. Want me to tell you what's around?",
        "Hello! What would you like to know?",
        "Hey there. I'm looking around with you.",
      ]),
    };

  const said = question.trim().replace(/[.?!]+$/, "");
  return {
    chat: true,
    text: `I heard: ${said}. I'm the simple version of Theia that runs in your browser, so I can tell you what's around you, what's ahead, how close things are, where something is, who's here, or the time.`,
  };
}
