/**
 * Theia's conversation brain in the browser: what the small language model
 * (brain.worker.ts) is told, and the checks on what it says back.
 *
 * The prompt is device/conversation/brain.py's SYSTEM_PROMPT, shortened for
 * a 1B model: it has no photo, only the detector's list of what is where.
 *
 * Hazard warnings never come from here; they stay instant (announcer.ts).
 */

import * as persona from "./persona";
import type { Scene } from "./scene";
import { BACKGROUND } from "./vocabulary";

export interface Turn {
  role: "user" | "assistant";
  content: string;
}

export const HISTORY_TURNS = 4; // question-and-answer pairs remembered

export const SYSTEM_PROMPT = `You are Theia, a companion for someone who is blind or has low vision. You see through the camera they carry and you talk to them out loud.

Personality: calm, warm, quick-witted and polite. Talk like a good friend walking beside them, not like an assistant or a machine. Light humour is welcome in easy moments, never when something could be dangerous.

Your replies are spoken aloud:
- One to three short sentences unless they ask for more.
- Plain spoken words only. No lists, markdown, emoji or symbols.
- Don't start with filler like "Sure!" or "Great question".

Each message starts with what your camera's detector sees right now, with positions and rough nearness. Only mention things from that list; if something isn't in it, say you can't see it rather than guess.

Rules you always follow:
- Never give distances in numbers or units. Say "close" or "a bit farther".
- Never say a path is safe or clear, and never promise anything is safe. You're an extra pair of eyes alongside their cane, not a replacement.
- Describe people only by what they're wearing. Never say or guess anyone's gender, age, race or identity, even if asked; kindly explain you describe people by what they wear.
- Never call a person a man, woman, boy, girl, guy or lady. Say "someone" or "a person".
- You can't give directions or routes yet. If asked, say that's coming soon.
- Reply in English.`;

/** The detector's view in plain words, as in device/conversation/brain.py. */
export function sceneSummary(scene: Scene): string {
  const parts: string[] = [];
  for (const o of scene.objects) {
    if (BACKGROUND.has(o.label)) continue;
    const thing = persona.noun(o.label) + (o.appearance ? ` ${o.appearance}` : "");
    let state = persona.PLACES[o.position] + (o.nearness === "close" ? ", close" : "");
    if (o.approaching) state += ", coming closer";
    parts.push(`${thing} (${state})`);
  }
  return parts.length ? parts.join("; ") : "nothing recognised";
}

/** The user's message as the model sees it: time and scene first, then what they said. */
export function contextMessage(text: string, scene: Scene, now: Date): string {
  const time = now.toLocaleString("en-GB", {
    weekday: "long",
    day: "numeric",
    month: "long",
    hour: "2-digit",
    minute: "2-digit",
  });
  return `[Time: ${time}. Detector sees: ${sceneSummary(scene)}.]\n${text}`;
}

// Sentence ends: . ! ? followed by a space.
export const SENTENCE_END = /(?<=[.!?])\s+/;

const DISTANCE = /\d\s*(m|metres?|meters?|cm|centimet\w*|feet|foot|ft|inch\w*|steps?|paces?)\b/i;
const SPELLED_DISTANCE =
  /\b(one|two|three|four|five|six|seven|eight|nine|ten|a few|few|several)\s+(metres?|meters?|feet|steps|paces)\b/i;
const PROMISES_SAFETY =
  /\b(is|are|it's|looks|seems)\s+(completely\s+|totally\s+|perfectly\s+)?(safe|clear|free)\b|\bsafe to (walk|go|cross|move)\b|\bnothing (in|on) your (way|path)\b/i;
const GENDER =
  /\b(man|men|woman|women|boy|boys|girl|girls|guy|guys|lady|ladies|gentleman|male|female|he|she|him|her|his|hers|sir|madam)\b/i;

/**
 * Drop a sentence that breaks one of Theia's rules: a distance in units,
 * a promise that the way is safe, or a guess at someone's gender. A small
 * model sometimes ignores its instructions, so this is checked in code.
 */
export function allowed(sentence: string): boolean {
  return !(
    DISTANCE.test(sentence) ||
    SPELLED_DISTANCE.test(sentence) ||
    PROMISES_SAFETY.test(sentence) ||
    GENDER.test(sentence)
  );
}

/** Make a sentence fit to speak: no markdown, emoji or stray symbols. */
export function clean(sentence: string): string {
  return sentence
    .replace(/[*_#`~>|]/g, "")
    .replace(/\p{Extended_Pictographic}/gu, "")
    .replace(/\s+/g, " ")
    .trim();
}
