"""
local.py - Answers Theia can give without the internet.

Simple keyword rules for the most useful questions: what's around me, who's
here and what are they wearing, and what time is it. Stage D adds the online
brain for everything else; these rules stay as its offline fallback.

Keywords are matched in English and Hindi, because Whisper writes Hindi
speech in Devanagari.
"""

from datetime import datetime

from persona import persona
from vision.vocabulary import BACKGROUND, PEOPLE
from world_state import Scene

ASK_SCENE = ("around", "see", "front", "describe", "look", "there", "surround",
             "सामने",       # saamne: in front
             "आसपास",       # aaspaas: around
             "दिख")                   # dikh: see
ASK_PEOPLE = ("wear", "dress", "cloth", "colour", "color", "who", "anyone", "anybody", "people",
              "कौन",                  # kaun: who
              "कपड़े",      # kapde: clothes
              "पहन")                  # pehen: wear
ASK_TIME = ("time", "clock", "समय", "टाइम", "बज")  # samay, time, baje


def _items(scene: Scene, people_only: bool) -> list[tuple]:
    return [(o.label, o.position, o.appearance) for o in scene.objects
            if o.label not in BACKGROUND and (o.label in PEOPLE or not people_only)]


def local_reply(text: str, scene: Scene, now: datetime) -> str | None:
    """An answer if the question matches a rule, else None."""
    t = text.lower()
    if any(word in t for word in ASK_PEOPLE):
        return persona.describe_people(_items(scene, people_only=True))
    if any(word in t for word in ASK_TIME):
        return persona.time_of_day(now)
    if any(word in t for word in ASK_SCENE):
        return persona.describe_scene(_items(scene, people_only=False))
    return None
