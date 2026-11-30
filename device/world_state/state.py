"""
state.py - The shared picture of "what is in front of the camera right now".

The detector writes to it; alerts (Stage B) and the conversation engine
(Stage D) read from it. Because those run on different threads, every access
goes through one lock. Readers get an immutable snapshot, so a scene can't
change halfway through being described.

The "short history" is the last ~1 second of box areas per tracked object,
which is what tells us whether something is approaching.
"""

import threading
import time
from collections import deque
from dataclasses import dataclass

import config
from vision import describe
from vision.detector import Detection


@dataclass(frozen=True)
class SceneObject:
    """One detected object, already translated into words."""
    track_id: int | None    # None if the tracker hasn't confirmed it yet
    label: str              # e.g. "chair"
    confidence: float
    box: describe.Box
    position: str           # "to your left" / "ahead" / "to your right"
    nearness: str           # "close" / "a bit farther"
    approaching: bool


@dataclass(frozen=True)
class Scene:
    """An immutable copy of the world state at one moment."""
    objects: tuple[SceneObject, ...]
    updated_at: float       # time.monotonic() of the last update, 0 = never


class WorldState:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._scene = Scene(objects=(), updated_at=0.0)
        # track_id -> recent (time, box area) samples
        self._areas: dict[int, deque[tuple[float, int]]] = {}
        self._last_seen: dict[int, float] = {}

    def update(self, detections: list[Detection], frame_width: int,
               frame_height: int, now: float | None = None) -> None:
        """Replace the current scene with a new set of detections."""
        now = time.monotonic() if now is None else now
        with self._lock:
            objects = []
            for d in detections:
                objects.append(SceneObject(
                    track_id=d.track_id,
                    label=d.label,
                    confidence=d.confidence,
                    box=d.box,
                    position=describe.position(d.box, frame_width),
                    nearness=describe.nearness(d.box, frame_height),
                    approaching=self._record_and_check(d, now),
                ))
            self._forget_old_tracks(now)
            self._scene = Scene(objects=tuple(objects), updated_at=now)

    def snapshot(self) -> Scene:
        """The current scene. Safe to keep and read from any thread."""
        with self._lock:
            return self._scene

    # --- internals (called with the lock held) ---

    def _record_and_check(self, d: Detection, now: float) -> bool:
        """Store this box's area and say whether the object is approaching."""
        if d.track_id is None:
            return False  # no ID, so no history to compare against

        samples = self._areas.setdefault(d.track_id, deque())
        samples.append((now, describe.area(d.box)))
        self._last_seen[d.track_id] = now

        # Drop samples older than the approach window.
        while samples and now - samples[0][0] > config.APPROACH_WINDOW_S:
            samples.popleft()

        oldest_time, oldest_area = samples[0]
        # Need at least half a window of history, or one noisy frame could
        # look like a big jump.
        if now - oldest_time < config.APPROACH_WINDOW_S / 2 or oldest_area == 0:
            return False
        return samples[-1][1] / oldest_area >= config.APPROACH_GROWTH

    def _forget_old_tracks(self, now: float) -> None:
        gone = [tid for tid, seen in self._last_seen.items()
                if now - seen > config.TRACK_FORGET_S]
        for tid in gone:
            del self._last_seen[tid]
            del self._areas[tid]
