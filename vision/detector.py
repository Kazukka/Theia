"""
detector.py - Finds and tracks objects in camera frames with YOLO.

Tracking (ByteTrack, built into Ultralytics) gives each object an ID that
stays the same across frames. Later stages use that ID to announce each
object once instead of on every frame.
"""

from dataclasses import dataclass

import torch
from ultralytics import YOLO, settings

import config


@dataclass(frozen=True)
class Detection:
    track_id: int | None                 # None until the tracker confirms it
    label: str                           # COCO class name, e.g. "chair"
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
        self.model = YOLO(model_path)

        # Map our class names to the model's class IDs so YOLO itself skips
        # everything else (faster than filtering afterwards).
        name_to_id = {name: i for i, name in self.model.names.items()}
        missing = [c for c in config.USEFUL_CLASSES if c not in name_to_id]
        if missing:
            print(f"These classes aren't in the model and will be skipped: {missing}")
        self.class_ids = [name_to_id[c] for c in config.USEFUL_CLASSES if c in name_to_id]

    def detect(self, frame) -> list[Detection]:
        """Run detection + tracking on one BGR frame."""
        result = self.model.track(
            frame,
            persist=True,               # keep track IDs between calls
            tracker="bytetrack.yaml",
            conf=config.CONFIDENCE_THRESHOLD,
            classes=self.class_ids,
            device=self.device,
            verbose=False,
        )[0]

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
