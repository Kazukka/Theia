"""
announcer.py - Decides what Theia says about the scene, and when.

It reads WorldState snapshots and returns Utterances. It never plays audio
and never uses a language model (hazard alerts must be fast and predictable),
so the same code serves the desktop app and the web mode.

Rules:
  - Hazards first: something that moves (a person, a car...) coming towards
    the user, or an obstacle (a pole, stairs, a chair...) close and ahead.
    One hazard per update (the most urgent), each object at most once per
    HAZARD_COOLDOWN_S. "Close in front" warnings for the same kind of thing
    repeat at most every CLOSE_REPEAT_S, even if the tracker gives it a new
    ID (otherwise someone standing still in front of the camera would be
    warned about again and again). Hazards interrupt other speech.
  - Each tracked object is announced once, after it has been seen for
    CONFIRM_S (so a one-frame false detection stays quiet). Background like
    walls and windows is never announced, only warned about.
  - The same kind of object isn't announced again within SAME_KIND_COOLDOWN_S,
    and ordinary announcements are at least ANNOUNCE_GAP_S apart.
  - Quiet mode (config.ANNOUNCE_NEW_OBJECTS = False, the default): no new
    object descriptions at all, only hazards.
"""

import random
import time
from dataclasses import dataclass

import config
from persona import persona
from vision.vocabulary import BACKGROUND, MOVERS, OBSTACLES
from world_state import Scene, SceneObject


@dataclass(frozen=True)
class Utterance:
    text: str
    hazard: bool  # True = interrupt whatever is being said


def is_coming(obj: SceneObject) -> bool:
    return obj.approaching and obj.label in MOVERS


def is_hazard(obj: SceneObject) -> bool:
    close_ahead = obj.nearness == "close" and obj.position == "ahead" and obj.label in OBSTACLES
    return is_coming(obj) or close_ahead


def hazard_text(obj: SceneObject) -> str:
    if is_coming(obj):
        return persona.hazard_approaching(obj.label, obj.position)
    return persona.hazard_close_ahead(obj.label)


class Announcer:
    def __init__(self, rng: random.Random | None = None, announce_new: bool | None = None) -> None:
        self.rng = rng or random.Random()
        # None = use config.ANNOUNCE_NEW_OBJECTS.
        self.announce_new = config.ANNOUNCE_NEW_OBJECTS if announce_new is None else announce_new
        self.first_seen: dict[int, float] = {}    # track_id -> first time seen
        self.last_seen: dict[int, float] = {}
        self.announced: set[int] = set()          # track_ids already spoken about
        self.last_hazard: dict[int, float] = {}   # track_id -> last warning time
        self.last_kind: dict[str, float] = {}     # label -> last time announced
        self.last_close: dict[str, float] = {}    # label -> last "close in front" warning
        self.last_normal = float("-inf")

    def update(self, scene: Scene, now: float | None = None) -> list[Utterance]:
        now = time.monotonic() if now is None else now
        tracked = [o for o in scene.objects if o.track_id is not None]
        for obj in tracked:
            self.first_seen.setdefault(obj.track_id, now)
            self.last_seen[obj.track_id] = now
        self._forget(now)

        said = []
        hazard = self._pick_hazard(tracked, now)
        if hazard is not None:
            said.append(Utterance(hazard_text(hazard), hazard=True))
            self.last_hazard[hazard.track_id] = now
            if not is_coming(hazard):
                self.last_close[hazard.label] = now
            self.announced.add(hazard.track_id)  # warned about it, so no "new object" line too
            self.last_kind[hazard.label] = now

        if not self.announce_new:
            return said  # quiet mode: hazards only
        new = self._pick_new(tracked, now)
        if new and now - self.last_normal >= config.ANNOUNCE_GAP_S:
            items = [(o.label, o.position, o.appearance) for o in new]
            said.append(Utterance(persona.describe_new(items, self.rng), hazard=False))
            self.last_normal = now
            for obj in new:
                self.announced.add(obj.track_id)
                self.last_kind[obj.label] = now
        return said

    def _pick_hazard(self, tracked: list[SceneObject], now: float) -> SceneObject | None:
        never = float("-inf")
        ready = [o for o in tracked if is_hazard(o)
                 and now - self.last_hazard.get(o.track_id, never) >= config.HAZARD_COOLDOWN_S
                 and (is_coming(o) or now - self.last_close.get(o.label, never) >= config.CLOSE_REPEAT_S)]
        if not ready:
            return None
        # Something coming towards the user beats something merely close;
        # then the nearest one.
        return max(ready, key=lambda o: (is_coming(o), o.closeness or 0.0))

    def _pick_new(self, tracked: list[SceneObject], now: float) -> list[SceneObject]:
        new = []
        for obj in tracked:
            if obj.track_id in self.announced or obj.label in BACKGROUND:
                continue
            if now - self.first_seen[obj.track_id] < config.CONFIRM_S:
                continue  # not confirmed yet
            if now - self.last_kind.get(obj.label, float("-inf")) < config.SAME_KIND_COOLDOWN_S:
                self.announced.add(obj.track_id)  # same kind was just mentioned: stay quiet about it
                continue
            new.append(obj)
        return new

    def _forget(self, now: float) -> None:
        """Drop objects that have been gone for a while, so memory doesn't grow."""
        gone = [tid for tid, seen in self.last_seen.items() if now - seen > config.TRACK_FORGET_S]
        for tid in gone:
            for table in (self.first_seen, self.last_seen, self.last_hazard):
                table.pop(tid, None)
            self.announced.discard(tid)
