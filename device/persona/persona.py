"""
persona.py - How Theia talks.

Theia is calm, warm, quick-witted and polite. All of its wording lives here,
so the desktop app and the web mode sound exactly the same.

Rules every sentence follows (tests/test_stage_b.py checks them):
  - natural sentences, never class labels, track IDs or confidence scores
  - no numbers and no units: Theia never states a distance
  - never promises safety ("safe", "all clear", "nothing ahead", ...)
  - wit only in greetings and goodbyes, never in warnings

Warnings (hazards and camera problems) have exactly one fixed wording each.
That keeps them instantly recognisable, and lets the voice generate them
once in advance (see fixed_phrases()).
"""

import random
from datetime import datetime

# How each detector label is said: (one of them, several of them).
NOUNS = {
    "person": ("someone", "people"),
    "chair": ("a chair", "chairs"),
    "couch": ("a sofa", "sofas"),
    "bed": ("a bed", "beds"),
    "dining table": ("a table", "tables"),
    "bicycle": ("a bicycle", "bicycles"),
    "motorcycle": ("a motorbike", "motorbikes"),
    "car": ("a car", "cars"),
    "bus": ("a bus", "buses"),
    "truck": ("a truck", "trucks"),
    "dog": ("a dog", "dogs"),
    "cat": ("a cat", "cats"),
    "bottle": ("a bottle", "bottles"),
    "cup": ("a cup", "cups"),
    "laptop": ("a laptop", "laptops"),
    "backpack": ("a backpack", "backpacks"),
    "handbag": ("a bag", "bags"),
    "suitcase": ("a suitcase", "suitcases"),
    "potted plant": ("a plant", "plants"),
    "tv": ("a TV", "TVs"),
}

# describe.position() words -> how Theia says them.
PLACES = {
    "to your left": "on your left",
    "ahead": "ahead of you",
    "to your right": "on your right",
}

COUNT_WORDS = {2: "two", 3: "three", 4: "four"}


def noun(label: str, count: int = 1) -> str:
    one, many = NOUNS.get(label, ("something", "some things"))
    if count == 1:
        return one
    return f"{COUNT_WORDS.get(count, 'several')} {many}"


def _join(parts: list[str]) -> str:
    """["a", "b", "c"] -> "a, b and c"."""
    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + " and " + parts[-1]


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
    "morning": ["Good morning, {name}. I'm awake and looking.",
                "Good morning, {name}. Let's see what today has in store."],
    "afternoon": ["Good afternoon, {name}. I'm here and looking.",
                  "Good afternoon, {name}. Ready when you are."],
    "evening": ["Good evening, {name}. I'm here and looking.",
                "Good evening, {name}. Let's have a look around."],
    "night": ["Hello, {name}. It's late, but I'm wide awake.",
              "Burning the midnight oil, {name}? I'm with you."],
}

GOODBYES = {
    "night": ["Good night, {name}. Sleep well.",
              "Good night, {name}. Don't stay up too late."],
    "other": ["Goodbye, {name}. Take care.",
              "See you later, {name}. Take care.",
              "Bye for now, {name}. I'll be here when you need me."],
}


def greeting(name: str, now: datetime, rng: random.Random = random) -> str:
    return rng.choice(GREETINGS[_part_of_day(now.hour)]).format(name=name)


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
    "{Thing} has come into view {place}.",
    "{Thing} just appeared {place}.",
    "Now there's {thing} {place}.",
]


def describe_new(items: list[tuple[str, str]], rng: random.Random = random) -> str:
    """One sentence for newly seen objects.

    items: (label, position) pairs, e.g. [("chair", "to your left"), ("person", "ahead")].
    """
    # A single new object gets a short "arrival" sentence.
    if len(items) == 1:
        label, position = items[0]
        thing, place = noun(label), PLACES[position]
        sentence = rng.choice(ARRIVAL_TEMPLATES)
        return sentence.format(Thing=thing[0].upper() + thing[1:], thing=thing, place=place)

    # Several: group by place, then count each kind within the place.
    groups = []
    for position, place in PLACES.items():
        counts: dict[str, int] = {}
        for label, pos in items:
            if pos == position:
                counts[label] = counts.get(label, 0) + 1
        if counts:
            groups.append(_join([noun(l, c) for l, c in counts.items()]) + " " + place)

    things = _join(groups)
    first_is_plural = things.split()[0] in ("two", "three", "four", "several")
    there = "There are" if first_is_plural else "There's"
    return rng.choice(SCENE_TEMPLATES).format(there=there, things=things)


# ---------------- Warnings (fixed wording, no wit) ----------------

def hazard_approaching(label: str, position: str) -> str:
    thing = noun(label)
    verb = "someone's" if thing == "someone" else f"{thing} is"
    return f"Careful, {verb} coming towards you, {PLACES[position]}."


def hazard_close_ahead(label: str) -> str:
    return f"Careful, there's {noun(label)} close in front of you."


CAMERA_UNAVAILABLE = "I can't open the camera, so I can't see anything. Please don't rely on me right now."
CAMERA_LOST = "I've lost the camera, so I can't see right now. Please don't rely on me until I say I'm back."
CAMERA_BACK = "The camera's back. I can see again."
CAMERA_GAVE_UP = "I still can't reach the camera, so I'm stopping. Please don't rely on me."
TOO_DARK = "It's too dark for me to see. I can't tell what's around you."
BLOCKED = "Something seems to be covering my camera. I can't see what's around you."
VIEW_OK = "That's better. I can see again."

VIEW_MESSAGES = [CAMERA_UNAVAILABLE, CAMERA_LOST, CAMERA_BACK, CAMERA_GAVE_UP,
                 TOO_DARK, BLOCKED, VIEW_OK]


def fixed_phrases(labels: list[str]) -> list[str]:
    """Every warning Theia can give, so the voice can prepare them in advance."""
    phrases = list(VIEW_MESSAGES)
    for label in labels:
        phrases.append(hazard_close_ahead(label))
        for position in PLACES:
            phrases.append(hazard_approaching(label, position))
    return phrases
