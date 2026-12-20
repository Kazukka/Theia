"""
local.py - Answers Theia can give without the internet.

Simple keyword rules for the most useful questions:
  - who's here and what are they wearing
  - what time is it
  - is the way ahead clear (never a promise)
  - anything near me / what's closest
  - is there a chair / where's the door (one thing, by name)
  - what's on my left / right / ahead
  - what's around me
The brain answers everything else; these rules stay as its offline fallback.

Keywords are matched in English and Hindi, because Whisper writes Hindi
speech in Devanagari.
"""

from datetime import datetime

from conversation.words import thing_asked_about
from persona import persona
from vision.vocabulary import BACKGROUND, OBSTACLES, PEOPLE
from world_state import Scene, SceneObject

ASK_SCENE = ("around", "see", "front", "describe", "look", "there", "surround",
             "सामने",       # saamne: in front
             "आसपास",       # aaspaas: around
             "दिख")                   # dikh: see
ASK_PEOPLE = ("wear", "dress", "cloth", "colour", "color", "who", "anyone", "anybody", "people",
              "कौन",                  # kaun: who
              "कपड़े",      # kapde: clothes
              "पहन")                  # pehen: wear
ASK_TIME = ("time", "clock", "समय", "टाइम", "बज")  # samay, time, baje
ASK_PATH = ("way clear", "path clear", "can i walk", "okay to walk", "ok to walk",
            "go straight", "in my way", "my path", "obstacle", "move forward", "keep going",
            "रास्ता")                 # raasta: the way
ASK_NEAR = ("near me", "close to me", "nearest", "closest", "how far", "how close",
            "anything near", "anything close", "पास")  # paas: near
ASK_FIND = ("is there", "are there", "where", "find", "do you see", "can you see",
            "any ", "कहाँ", "कहां")    # kahaan: where
ASK_SIDE = {
    "to your left": ("my left", "left side", "the left", "बाएं", "बाईं"),     # baayen: left
    "to your right": ("my right", "right side", "the right", "दाएं", "दाईं"),  # daayen: right
    "ahead": ("ahead", "in front", "straight"),
}


def _items(objects) -> list[tuple]:
    return [(o.label, o.position, o.appearance) for o in objects]


def _visible(scene: Scene) -> list[SceneObject]:
    return [o for o in scene.objects if o.label not in BACKGROUND]


def _where(o: SceneObject) -> str:
    it = "they're" if o.label in PEOPLE or persona.is_plural(o.label) else "it's"
    near = f", and {it} close" if o.nearness == "close" else ", a bit farther away"
    return persona.PLACES[o.position] + near


def _nearest(objects: list[SceneObject]) -> SceneObject:
    return max(objects, key=lambda o: (o.nearness == "close", o.closeness or 0.0))


def answer_path(scene: Scene) -> str:
    """"Is the way clear?" Honest, never a promise."""
    blocking = [o for o in scene.objects
                if o.position == "ahead" and o.nearness == "close" and o.label in OBSTACLES]
    if blocking:
        return f"Careful, there's {persona.noun(_nearest(blocking).label)} close in front of you."
    ahead = [o for o in _visible(scene) if o.position == "ahead"]
    if ahead:
        return (f"I can see {persona.noun(_nearest(ahead).label)} ahead of you, a bit farther away. "
                "I can miss things, so keep your cane going.")
    return persona.NOTHING_RECOGNISED


def answer_near(scene: Scene) -> str:
    visible = _visible(scene)
    if not visible:
        return persona.NOTHING_RECOGNISED
    o = _nearest(visible)
    return f"The nearest thing I can see is {persona.noun(o.label)} {_where(o)}."


def answer_find(label: str, scene: Scene) -> str:
    """"Is there a chair?" / "Where's the door?" """
    found = [o for o in scene.objects if o.label == label]
    if not found:
        none = persona.noun(label)
        if none.startswith("some "):
            none = "any " + none[5:]
        return (f"I can't see {none} right now. "
                "Ask me to tell you when I see one, and I'll keep looking.")
    if len(found) == 1:
        there = "There are" if persona.is_plural(label) else "There's"
        return f"{there} {persona.noun(label)} {_where(found[0])}."
    places = []
    for o in sorted(found, key=lambda o: list(persona.PLACES).index(o.position)):
        if persona.PLACES[o.position] not in places:
            places.append(persona.PLACES[o.position])
    return f"I can see {persona.noun(label, len(found))}, {persona._join(places)}."


def answer_side(position: str, scene: Scene) -> str:
    here = [o for o in _visible(scene) if o.position == position]
    if not here:
        return f"I can't see anything I recognise {persona.PLACES[position]}."
    return persona.describe_scene(_items(here))


def local_reply(text: str, scene: Scene, now: datetime) -> str | None:
    """An answer if the question matches a rule, else None."""
    t = text.lower().replace("’", "'")
    if any(word in t for word in ASK_PEOPLE):
        return persona.describe_people(_items(o for o in _visible(scene) if o.label in PEOPLE))
    if any(word in t for word in ASK_TIME):
        return persona.time_of_day(now)
    if any(word in t for word in ASK_PATH):
        return answer_path(scene)
    if any(word in t for word in ASK_NEAR):
        return answer_near(scene)
    thing = thing_asked_about(t)
    if thing and (any(word in t for word in ASK_FIND) or len(t.split()) <= 3):
        return answer_find(thing, scene)
    for position, words in ASK_SIDE.items():
        if any(word in t for word in words):
            return answer_side(position, scene)
    if any(word in t for word in ASK_SCENE):
        return persona.describe_scene(_items(_visible(scene)))
    return None
