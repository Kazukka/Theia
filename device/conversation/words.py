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
