"""
state.py - The shared picture of "what is in front of the camera right now".

The detector writes to it; alerts (Stage B) and the conversation engine
(Stage D) read from it. Because those run on different threads, every access
goes through one lock. Readers get an immutable snapshot, so a scene can't
change halfway through being described.

The "short history" is the last ~1 second of box areas per tracked object,
which is what tells us whether something is approaching.

Boxes and closeness are smoothed per tracked object (a moving average), so
the display doesn't jitter from frame to frame. The approach check uses the
raw boxes, so smoothing never delays a warning.
"""

import threading
import time
from collections import deque
from dataclasses import dataclass

import numpy as np

import config
from vision import appearance, describe
from vision.detector import Detection
from vision.vocabulary import PEOPLE


@dataclass(frozen=True)
class SceneObject:
    """One detected object, already translated into words."""
    track_id: int | None    # None if the tracker hasn't confirmed it yet
    label: str              # e.g. "chair"
    confidence: float
    box: describe.Box       # smoothed
    offset: float           # -1 (left edge) .. 1 (right edge)
    closeness: float | None # 0 (far) .. 1 (near) from depth; None without depth
    position: str           # "to your left" / "ahead" / "to your right"
    nearness: str           # "close" / "a bit farther"
    approaching: bool
    appearance: str | None = None  # people only, e.g. "in a red top"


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
        # track_id -> smoothed (box as floats, closeness)
        self._smoothed: dict[int, tuple[list[float], float | None]] = {}

    def update(self, detections: list[Detection], frame_width: int,
               frame_height: int, closeness_map: np.ndarray | None = None,
               now: float | None = None, frame: np.ndarray | None = None) -> None:
        """Replace the current scene with a new set of detections.

        closeness_map is the latest output of DepthEstimator.estimate(),
        or None when depth is turned off. frame is the camera image, used to
        describe what people are wearing (None skips that).
        """
        now = time.monotonic() if now is None else now
        with self._lock:
            objects = []
            for d in detections:
                closeness = None
                if closeness_map is not None:
                    closeness = describe.box_closeness(closeness_map, d.box)
                approaching = self._record_and_check(d, now)
                box, closeness = self._smooth(d, closeness)
                objects.append(SceneObject(
                    track_id=d.track_id,
                    label=d.label,
                    confidence=d.confidence,
                    box=box,
                    offset=describe.offset(box, frame_width),
                    closeness=closeness,
                    position=describe.position(box, frame_width),
                    nearness=describe.nearness(box, frame_height, closeness),
                    approaching=approaching,
                    appearance=(appearance.clothing(frame, d.box)
                                if frame is not None and d.label in PEOPLE else None),
                ))
            self._forget_old_tracks(now)
            self._scene = Scene(objects=tuple(objects), updated_at=now)

    def snapshot(self) -> Scene:
        """The current scene. Safe to keep and read from any thread."""
        with self._lock:
            return self._scene

    # --- internals (called with the lock held) ---

    def _smooth(self, d: Detection,
                closeness: float | None) -> tuple[describe.Box, float | None]:
        """Moving average of this object's box and closeness.

        new = old + SMOOTHING * (measured - old). Objects without a track ID
        can't be matched across frames, so they are returned unchanged.
        """
        if d.track_id is None:
            return d.box, closeness
        a = config.SMOOTHING
        previous = self._smoothed.get(d.track_id)
        if previous is None:
            box, close = [float(v) for v in d.box], closeness
        else:
            old_box, old_close = previous
            box = [o + a * (n - o) for o, n in zip(old_box, d.box)]
            if closeness is None or old_close is None:
                close = closeness
            else:
                close = old_close + a * (closeness - old_close)
        self._smoothed[d.track_id] = (box, close)
        return tuple(int(round(v)) for v in box), close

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
            self._smoothed.pop(tid, None)
