"""
mood.py - A quiet guess of how the user is feeling.

After each answer, Theia guesses the user's mood from their words: one of
MOODS. It is never said out loud. The latest guesses are kept for the diary
(memory/diary.py), so tomorrow Theia can ask "yesterday seemed rough, how
are you today?".

With a brain, the brain makes the guess (a tiny JSON answer, after the
spoken answer is finished, so it never delays it). Offline, simple keywords.
"""

import json
import re

MOODS = ("happy", "okay", "tired", "stressed", "sad", "angry", "unknown")

# For the brain: what to answer, in one line.
MOOD_REQUEST = ('(Not for speaking. From the user\'s own words in their last message only, '
                'guess how they feel. Reply with JSON only, like {"mood": "okay"}. '
                'The mood is one of: ' + ", ".join(MOODS) + '. Use "unknown" if their words '
                "don't show it.)")

# Offline: words that usually show a mood (English, Hinglish, Hindi). Latin
# words must match whole words ("low" must not match "follow"); Devanagari
# matches anywhere, because Hindi words change their endings.
MOOD_WORDS = {
    "sad": ("sad", "low", "down", "upset", "lonely", "cry", "crying", "miss you", "depressed",
            "hopeless", "heartbroken", "dukhi", "udaas", "दुखी", "उदास", "रोना"),
    "angry": ("angry", "furious", "hate", "useless", "stupid", "annoyed", "irritated", "pissed",
              "fed up", "gussa", "गुस्सा"),
    "stressed": ("stress", "stressed", "stressful", "anxious", "worried", "nervous", "scared",
                 "panic", "panicking", "tension", "pareshan", "परेशान", "टेंशन", "डर"),
    "tired": ("tired", "exhausted", "sleepy", "worn out", "drained", "thak", "thaka", "thaki",
              "थक", "नींद"),
    "happy": ("happy", "great", "awesome", "amazing", "excited", "yay", "love it", "passed",
              "brilliant", "fantastic", "khush", "खुश", "बढ़िया", "मज़ा"),
}


def _says(text: str, word: str) -> bool:
    if word.isascii():
        return re.search(rf"(^|[^a-z']){re.escape(word)}([^a-z']|$)", text) is not None
    return word in text


def mood_from_words(text: str) -> str:
    """Offline guess from keywords. The first matching mood wins (sad before happy)."""
    t = text.lower().replace("’", "'")
    for mood, words in MOOD_WORDS.items():
        if any(_says(t, word) for word in words):
            return mood
    return "unknown"


def parse_mood(raw: str) -> str:
    """The mood from a brain's JSON answer; "unknown" if it is missing or odd."""
    match = re.search(r"\{.*\}", raw or "", re.DOTALL)
    if not match:
        return "unknown"
    try:
        mood = str(json.loads(match.group(0)).get("mood", "")).strip().lower()
    except (ValueError, AttributeError):
        return "unknown"
    return mood if mood in MOODS else "unknown"
