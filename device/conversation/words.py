"""
words.py - Working out which thing the user is talking about.

"Is there a lift?" means the "elevator" in Theia's vocabulary; "tell me when
you see a bus" means: watch for "bus". Used by the offline answers and the
watch-for feature, with or without the brain.

Ported from the website's in-browser demo (src/lib/theia-browser/answers.ts).
"""

import re

from vision.vocabulary import VOCABULARY

# Words people use for things in the vocabulary.
SYNONYMS = {
    "kid": "child", "kids": "child", "children": "child",
    "couch": "sofa", "tv": "television",
    "mobile": "phone", "cellphone": "phone", "cell phone": "phone", "smartphone": "phone",
    "staircase": "stairs", "stair": "stairs", "steps": "stairs",
    "lift": "elevator",
    "bin": "trash can", "garbage": "trash can", "dust bin": "dustbin",
    "mouse": "computer mouse",
    "zebra crossing": "crosswalk", "zebra": "crosswalk",
    "auto": "auto rickshaw", "rickshaw": "auto rickshaw",
    "bike": "bicycle", "cycle": "bicycle", "motorbike": "motorcycle",
    "specs": "glasses", "spectacles": "glasses",
    "fridge": "refrigerator", "almirah": "wardrobe", "purse": "handbag",
    "plant": "potted plant", "tap": "sink",
    "washroom": "toilet", "bathroom": "toilet",
    "post": "pole", "kerb": "curb",
    "entrance": "door", "exit": "door",
    "anyone": "person", "anybody": "person", "someone": "person", "somebody": "person",
    "people": "person",
}

# "Tell me when you see a door", "let me know if a bus comes", "look out for stairs".
WATCH_PHRASES = ("tell me when", "tell me if", "let me know when", "let me know if",
                 "look out for", "watch for", "watch out for", "keep an eye out for",
                 "keep looking for", "warn me when", "warn me if",
                 "बताना जब", "बता देना")   # batana jab, bata dena: tell me (when)
STOP_WATCH_PHRASES = ("stop looking", "stop watching", "forget it", "never mind",
                      "nevermind", "don't look for")


# One pattern per name, longest first, so "glass door" beats "door"; plurals
# count ("chairs" -> "chair"). Built once when the module loads.
_PATTERNS = [
    (re.compile(r"(^|[^a-z])" + word.replace(" ", r"\s+") + r"(e?s)?([^a-z]|$)"),
     SYNONYMS.get(word, word))
    for word in sorted(set(VOCABULARY) | set(SYNONYMS), key=len, reverse=True)
]


def _clean(text: str) -> str:
    return text.lower().replace("’", "'").strip()


def thing_asked_about(text: str) -> str | None:
    """The vocabulary name the text is about, if any ("is there a lift" -> "elevator")."""
    t = _clean(text)
    for pattern, name in _PATTERNS:
        if pattern.search(t):
            return name
    return None


def watch_request(text: str) -> str | None:
    """The thing to watch for if the user asked to be told when it appears."""
    t = _clean(text)
    if not any(phrase in t for phrase in WATCH_PHRASES):
        return None
    return thing_asked_about(t)


def stop_watch_request(text: str) -> bool:
    t = _clean(text)
    return any(phrase in t for phrase in STOP_WATCH_PHRASES)


# ---------------- Memory commands ----------------

RECALL = ("what do you remember about me", "what do you know about me",
          "what have you remembered", "what do you remember of me")
FORGET_ALL = ("forget everything", "forget all", "delete your memory", "erase your memory",
              "wipe your memory", "delete everything you know", "delete the diary")
FORGET_YESTERDAY = ("forget yesterday", "forget about yesterday", "forget what i said yesterday")
FORGET_TODAY = ("forget today", "forget about today", "forget what i said today")
REMEMBER = re.compile(r"^(?:(?:hey|ok|okay|please|theia)[, ]+)*(?:can you |could you )?"
                      r"remember(?: that)?[, ]+(.+)$")
YES = ("yes", "yeah", "yep", "yup", "sure", "do it", "confirm", "go ahead", "haan", "ha",
       "हाँ", "हां", "जी")
NO = ("no", "nope", "don't", "dont", "keep", "cancel", "nahi", "nahin", "नहीं", "मत")
GOODBYE = ("bye", "goodbye", "good night", "see you", "talk later", "अलविदा")


def _says(text: str, phrases) -> bool:
    """Any phrase as whole words (Latin) or anywhere (Devanagari)."""
    return any(re.search(rf"(^|[^a-z']){re.escape(p)}([^a-z']|$)", text) if p.isascii()
               else p in text for p in phrases)


def memory_command(text: str) -> tuple[str, str] | None:
    """("recall" | "forget_all" | "forget_yesterday" | "forget_today" | "remember", detail)."""
    t = _clean(text).rstrip(".!?")
    if _says(t, RECALL):
        return ("recall", "")
    if _says(t, FORGET_ALL):
        return ("forget_all", "")
    if _says(t, FORGET_YESTERDAY):
        return ("forget_yesterday", "")
    if _says(t, FORGET_TODAY):
        return ("forget_today", "")
    match = REMEMBER.match(t)
    if match and len(match.group(1).split()) >= 2:
        # Their own words, with their capitals ("I take the bus at nine").
        original = text.replace("’", "'").strip().rstrip(".!?")
        return ("remember", original[match.start(1):match.end(1)].strip())
    return None


def is_yes(text: str) -> bool:
    t = _clean(text)
    return _says(t, YES) and not _says(t, NO)


def is_no(text: str) -> bool:
    return _says(_clean(text), NO)


def says_goodbye(text: str) -> bool:
    return _says(_clean(text), GOODBYE)
