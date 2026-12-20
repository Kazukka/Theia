"""
watcher.py - "Tell me when you see a door."

The user asks Theia to look out for one thing. Every frame the pipeline
checks the scene; the first time that thing is in view, Theia says so once
and stops watching. It also stops after WATCH_TIMEOUT_S, or when the user
says "stop looking".

Only one thing is watched at a time: a new request replaces the old one.
Never a hazard: real warnings still come first.
"""

import threading
import time

import config
from persona import persona
from vision.vocabulary import PEOPLE
from world_state import Scene


class Watcher:
    def __init__(self) -> None:
        self.lock = threading.Lock()  # set from the answer thread, checked from the camera loop
        self.label: str | None = None
        self.until = 0.0

    def watch(self, label: str, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        with self.lock:
            self.label = label
            self.until = now + config.WATCH_TIMEOUT_S

    def stop(self) -> None:
        with self.lock:
            self.label = None

    @property
    def watching(self) -> str | None:
        return self.label

    def check(self, scene: Scene, now: float | None = None) -> str | None:
        """The sentence to say if the watched thing just came into view, else None."""
        now = time.monotonic() if now is None else now
        with self.lock:
            if self.label is None:
                return None
            if now > self.until:
                self.label = None  # gave up quietly
                return None
            found = [o for o in scene.objects if o.label == self.label]
            if not found:
                return None
            self.label = None  # say it once, then stop watching
        # The nearest one, if there are several.
        o = max(found, key=lambda o: (o.nearness == "close", o.closeness or 0.0))
        it = "they're" if o.label in PEOPLE or persona.is_plural(o.label) else "it's"
        close = f", and {it} close" if o.nearness == "close" else ""
        return f"There it is: {persona.noun(o.label)} {persona.PLACES[o.position]}{close}."


def confirm(label: str) -> str:
    """What Theia says when it starts watching."""
    return f"Okay, I'll tell you when I see {persona.noun(label)}."
