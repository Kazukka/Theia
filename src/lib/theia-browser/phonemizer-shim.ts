/**
 * Stand-in for the "phonemizer" package (eSpeak NG, which turns text into
 * the sounds Kokoro speaks). Bundling that package breaks it: its English
 * voice data goes missing and every sentence fails with "Invalid language
 * identifier". The original, unbundled file works, so vite.config.ts points
 * "phonemizer" here and this loads the original file at runtime.
 */

const URL = "https://cdn.jsdelivr.net/npm/phonemizer@1.2.1/dist/phonemizer.js";

type Phonemizer = { phonemize: (text: string, language?: string) => Promise<string[]> };
let loading: Promise<Phonemizer> | null = null;

export async function phonemize(text: string, language = "en-us"): Promise<string[]> {
  loading ??= import(/* @vite-ignore */ URL) as Promise<Phonemizer>;
  return (await loading).phonemize(text, language);
}
