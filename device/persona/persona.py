"""
persona.py - How Theia talks.

Theia is an original companion: calm, warm, quick-witted and polite, more
like a friend walking with you than a machine reading out a list. All of
its wording lives here, so the desktop app and the web mode sound the same.

Rules every sentence follows (tests/test_stage_b.py checks them):
  - natural sentences, never class labels, track IDs or confidence scores
  - no numbers and no units: Theia never states a distance
  - never promises safety ("safe", "all clear", "nothing ahead", ...)
  - people are described by what they wear, never by gender, age or identity
  - wit only in greetings and goodbyes, never in warnings

Warnings (hazards and camera problems) have exactly one fixed wording each.
That keeps them instantly recognisable, and lets the voice generate them
once in advance (see fixed_phrases()).
"""

import random
from datetime import datetime

from vision.vocabulary import MOVERS, OBSTACLES

# Names that don't follow the normal "a X" / "Xs" pattern: (one, several).
SPECIAL_NOUNS = {
    "person": ("someone", "people"),
    "child": ("a child", "children"),
    "stairs": ("some stairs", "stairs"),
    "keys": ("some keys", "keys"),
    "glasses": ("a pair of glasses", "pairs of glasses"),
    "sunglasses": ("a pair of sunglasses", "pairs of sunglasses"),
    "headphones": ("a pair of headphones", "pairs of headphones"),
    "earphones": ("a pair of earphones", "pairs of earphones"),
    "food": ("some food", "some food"),
    "fruit": ("some fruit", "some fruit"),
    "bread": ("some bread", "some bread"),
    "paper": ("some paper", "some paper"),
    "medicine": ("some medicine", "some medicine"),
    "computer mouse": ("a mouse", "mice"),
    "television": ("a TV", "TVs"),
    "cable on floor": ("a cable on the floor", "cables on the floor"),
    "crosswalk": ("a zebra crossing", "zebra crossings"),
    "trash can": ("a bin", "bins"),
    "knife": ("a knife", "knives"),
    "shelf": ("a shelf", "shelves"),
    "glass": ("a glass", "glasses"),
}
# Names that take "are" even when there is only one of them.
PLURAL_ONLY = {"stairs", "keys"}

# describe.position() words -> how Theia says them.
PLACES = {
    "to your left": "on your left",
    "ahead": "ahead of you",
    "to your right": "on your right",
}

COUNT_WORDS = {2: "two", 3: "three", 4: "four"}


def _plural(word: str) -> str:
    if word.endswith(("s", "x", "ch", "sh")):
        return word + "es"
    if word.endswith("y") and word[-2] not in "aeiou":
        return word[:-1] + "ies"
    return word + "s"


def noun(label: str, count: int = 1) -> str:
    """How to say `count` of a thing: "a chair", "an umbrella", "two people"."""
    if label in SPECIAL_NOUNS:
        one, many = SPECIAL_NOUNS[label]
    else:
        one = ("an " if label[0] in "aeiou" else "a ") + label
        many = _plural(label)
    if count == 1:
        return one
    if many.startswith("some "):
        return many
    return f"{COUNT_WORDS.get(count, 'several')} {many}"


def is_plural(label: str, count: int = 1) -> bool:
    return count > 1 or label in PLURAL_ONLY


def _join(parts: list[str]) -> str:
    """["a", "b", "c"] -> "a, b and c"."""
    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def _capitalise(text: str) -> str:
    return text[0].upper() + text[1:]


# ---------------- Greetings and goodbyes ----------------

def _part_of_day(hour: int) -> str:
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 17:
        return "afternoon"
    if 17 <= hour < 22:
        return "evening"
    return "night"


GREETINGS = {
    "morning": ["Good morning, {name}. I'm up and looking around with you.",
                "Morning, {name}. Let's see what today has in store.",
                "Good morning, {name}. Coffee first, or shall we go?"],
    "afternoon": ["Good afternoon, {name}. I'm here and looking.",
                  "Hey {name}, good afternoon. Ready when you are.",
                  "Good afternoon, {name}. Where are we off to?"],
    "evening": ["Good evening, {name}. I'm here and looking.",
                "Evening, {name}. Let's have a look around.",
                "Good evening, {name}. Nice to be back with you."],
    "night": ["Hello, {name}. It's late, but I'm wide awake.",
              "Burning the midnight oil, {name}? I'm with you."],
}

GOODBYES = {
    "night": ["Good night, {name}. Sleep well.",
              "Good night, {name}. Don't stay up too late."],
    "other": ["Bye, {name}. Take care.",
              "See you later, {name}. Take care of yourself.",
              "Bye for now, {name}. I'll be here when you need me."],
}


def greeting(name: str, now: datetime, rng: random.Random = random) -> str:
    return rng.choice(GREETINGS[_part_of_day(now.hour)]).format(name=name)


WEB_GREETINGS = [
    "Hello, I'm Theia. Point your camera around and I'll tell you what I notice. "
    "Hold the talk button whenever you want to ask me something.",
    "Hi there, I'm Theia. I'll describe what your camera sees and warn you if something's close. "
    "Hold the talk button to ask me anything.",
]

# Played by the website (pre-generated, see server/make_offline_clip.py) when
# the connection drops, so silence is never mistaken for a clear path.
OFFLINE_CLIP = ("Theia is offline right now, so I can't see anything. "
                "Please don't rely on me until I'm back.")


def web_greeting(rng: random.Random = random) -> str:
    """Greeting for a website visitor (we don't know their name)."""
    return rng.choice(WEB_GREETINGS)


def goodbye(name: str, now: datetime, rng: random.Random = random) -> str:
    key = "night" if _part_of_day(now.hour) == "night" else "other"
    return rng.choice(GOODBYES[key]).format(name=name)


# ---------------- Describing new objects ----------------

SCENE_TEMPLATES = [
    "{there} {things}.",
    "I can see {things}.",
    "I spot {things}.",
]
ARRIVAL_TEMPLATES = [
    "{Thing} {have} come into view {place}.",
    "{Thing} just appeared {place}.",
    "Now there {be} {thing} {place}.",
]


def describe_new(items: list[tuple], rng: random.Random = random) -> str:
    """One sentence for newly seen objects.

    items: (label, position) or (label, position, appearance) tuples, e.g.
    [("chair", "to your left"), ("person", "ahead", "in a red top")].
    """
    items = [tuple(i) + (None,) * (3 - len(i)) for i in items]

    # A single new object gets a short "arrival" sentence.
    if len(items) == 1:
        label, position, looks = items[0]
        thing = noun(label) + (f" {looks}" if looks else "")
        plural = is_plural(label)
        sentence = rng.choice(ARRIVAL_TEMPLATES)
        return sentence.format(Thing=_capitalise(thing), thing=thing, place=PLACES[position],
                               have="have" if plural else "has", be="are" if plural else "is")

    things, first_plural = _group(items)
    there = "There are" if first_plural else "There's"
    return rng.choice(SCENE_TEMPLATES).format(there=there, things=things)


def _group(items: list[tuple]) -> tuple[str, bool]:
    """Group objects by place and count each kind: ("two people ahead of you
    and a chair on your left", True if the first thing named is plural)."""
    groups, first_plural = [], None
    for position, place in PLACES.items():
        here = [i for i in items if i[1] == position]
        if not here:
            continue
        counts: dict[str, int] = {}
        looks: dict[str, str | None] = {}
        for label, _, appearance in here:
            counts[label] = counts.get(label, 0) + 1
            looks[label] = appearance
        parts = []
        for label, count in counts.items():
            part = noun(label, count)
            if count == 1 and looks[label]:
                part += f" {looks[label]}"
            parts.append(part)
            if first_plural is None:
                first_plural = is_plural(label, count)
        groups.append(_join(parts) + " " + place)
    return _join(groups), bool(first_plural)


# ---------------- Answers to simple questions ----------------

NOTHING_RECOGNISED = ("I can't see anything I recognise right now. "
                      "That doesn't mean the way is clear, so please take care.")
NOBODY_VISIBLE = "I can't see anyone right now."
DIDNT_CATCH = "Sorry, I didn't catch that. Hold the space bar while you speak."


def describe_scene(items: list[tuple]) -> str:
    """Everything in view, for "what's around me?". items as in describe_new."""
    items = [tuple(i) + (None,) * (3 - len(i)) for i in items]
    if not items:
        return NOTHING_RECOGNISED
    things, _ = _group(items)
    return f"Right now I can see {things}."


def describe_people(items: list[tuple]) -> str:
    """People and what they wear, for "what is she wearing?"."""
    if not items:
        return NOBODY_VISIBLE
    parts = []
    for label, position, looks in items:
        who = noun(label) + (f" {looks}" if looks else "")
        parts.append(f"{who} {PLACES[position]}")
    sentence = _capitalise(_join(parts)) + "."
    if not any(looks for _, _, looks in items):
        sentence += " I can't make out their clothes clearly."
    return sentence


HOUR_WORDS = ["twelve", "one", "two", "three", "four", "five", "six", "seven",
              "eight", "nine", "ten", "eleven"]
MINUTE_WORDS = {5: "five past", 10: "ten past", 15: "quarter past", 20: "twenty past",
                25: "twenty-five past", 30: "half past", 35: "twenty-five to",
                40: "twenty to", 45: "quarter to", 50: "ten to", 55: "five to"}


def time_of_day(now: datetime) -> str:
    """The time in words, rounded to five minutes: "It's about twenty past nine in the evening." """
    minutes = round(now.minute / 5) * 5
    hour = now.hour + (1 if minutes > 30 else 0)
    minutes %= 60  # 60 means the next hour, already added above
    word = HOUR_WORDS[hour % 12]
    clock = f"{word} o'clock" if minutes == 0 else f"{MINUTE_WORDS[minutes]} {word}"
    part = {"morning": "in the morning", "afternoon": "in the afternoon",
            "evening": "in the evening", "night": "at night"}[_part_of_day(hour % 24)]
    about = "" if now.minute % 5 == 0 else "about "
    if minutes == 0 and hour % 12 == 0:
        return f"It's {about}{'midnight' if hour % 24 == 0 else 'midday'}."
    return f"It's {about}{clock} {part}."


def heard_only(text: str) -> str:
    """Offline, for questions the keyword answers can't handle."""
    said = text.strip().rstrip(".?!")
    return (f"I heard you say: {said}. I'm offline, so I can only tell you what's "
            "around you, who's here and what they're wearing, or the time.")


BRAIN_UNREACHABLE = "I can't reach my online brain right now, so here's what I can tell you offline."
BRAIN_DECLINED = "Sorry, that's something I can't help with."


# ---------------- Warnings (fixed wording, no wit) ----------------

def hazard_approaching(label: str, position: str) -> str:
    thing = noun(label)
    if thing == "someone":
        subject = "someone's"
    else:
        subject = f"{thing} {'are' if is_plural(label) else 'is'}"
    return f"Careful, {subject} coming towards you, {PLACES[position]}."


def hazard_close_ahead(label: str) -> str:
    there = "there are" if is_plural(label) else "there's"
    return f"Careful, {there} {noun(label)} close in front of you."


CAMERA_UNAVAILABLE = "I can't open the camera, so I can't see anything. Please don't rely on me right now."
CAMERA_LOST = "I've lost the camera, so I can't see right now. Please don't rely on me until I say I'm back."
CAMERA_BACK = "The camera's back. I can see again."
CAMERA_GAVE_UP = "I still can't reach the camera, so I'm stopping. Please don't rely on me."
TOO_DARK = "It's too dark for me to see. I can't tell what's around you."
BLOCKED = "Something seems to be covering my camera. I can't see what's around you."
VIEW_OK = "That's better. I can see again."

VIEW_MESSAGES = [CAMERA_UNAVAILABLE, CAMERA_LOST, CAMERA_BACK, CAMERA_GAVE_UP,
                 TOO_DARK, BLOCKED, VIEW_OK]


def fixed_phrases() -> list[str]:
    """Every warning Theia can give, so the voice can prepare them in advance."""
    phrases = list(VIEW_MESSAGES)
    for label in sorted(OBSTACLES):
        phrases.append(hazard_close_ahead(label))
    for label in sorted(MOVERS):
        for position in PLACES:
            phrases.append(hazard_approaching(label, position))
    return phrases
