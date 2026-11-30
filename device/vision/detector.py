"""
detector.py - Finds and tracks objects in camera frames with YOLOE.

YOLOE looks for the things listed in vision/vocabulary.py; the list is built
into the model by vision/prepare_vocabulary.py.

Tracking (ByteTrack, built into Ultralytics) gives each object an ID that
stays the same across frames. Later stages use that ID to announce each
object once instead of on every frame.
"""

import os
from dataclasses import dataclass

import torch
from ultralytics import YOLOE, settings

import config
from vision.vocabulary import VOCABULARY


@dataclass(frozen=True)
class Detection:
    track_id: int | None                 # None until the tracker confirms it
    label: str                           # name from the vocabulary, e.g. "chair"
    confidence: float                    # 0..1
    box: tuple[int, int, int, int]       # x1, y1, x2, y2 in pixels


def choose_device(requested: str) -> str:
    """Return "cuda" or "cpu", explaining any fallback."""
    if requested == "cpu":
        return "cpu"
    if torch.cuda.is_available():
        return "cuda"
    if requested == "cuda":
        print("DEVICE is 'cuda' but PyTorch can't see a GPU "
              f"(torch {torch.__version__}, CUDA build {torch.version.cuda}). "
              "Using the CPU instead.")
    return "cpu"


class Detector:
    def __init__(self, model_path: str = config.MODEL_PATH) -> None:
        # Ultralytics sends anonymous usage stats by default. Turn that off:
        # Theia should not talk to the internet unless it has to.
        settings.update({"sync": False})

        self.device = choose_device(config.DEVICE)
        if not os.path.exists(model_path):
            raise RuntimeError(f"{model_path} is missing. Run: python -m vision.prepare_vocabulary")
        self.model = YOLOE(model_path)

        # The vocabulary is built into the model, so a changed vocabulary.py
        # does nothing until the model is rebuilt. Say so instead of failing quietly.
        if list(self.model.names.values()) != VOCABULARY:
            print("vision/vocabulary.py has changed since the detector was built. "
                  "Run: python -m vision.prepare_vocabulary")
        self.fresh = True  # the next frame starts new tracks

    def reset_tracking(self) -> None:
        """Forget all tracked objects, e.g. when a new web visitor connects."""
        self.fresh = True

    def detect(self, frame) -> list[Detection]:
        """Run detection + tracking on one BGR frame."""
        result = self.model.track(
            frame,
            persist=not self.fresh,     # keep track IDs between calls
            tracker="bytetrack.yaml",
            conf=config.CONFIDENCE_THRESHOLD,
            device=self.device,
            verbose=False,
        )[0]

        self.fresh = False
        boxes = result.boxes
        ids = boxes.id.int().tolist() if boxes.id is not None else [None] * len(boxes)
        detections = []
        for track_id, cls, conf, xyxy in zip(ids, boxes.cls.int().tolist(),
                                             boxes.conf.tolist(), boxes.xyxy.tolist()):
            detections.append(Detection(
                track_id=track_id,
                label=self.model.names[cls],
                confidence=conf,
                box=tuple(int(v) for v in xyxy),
            ))
        return detections
