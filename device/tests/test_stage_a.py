"""
Stage A smoke test: position/nearness words, approach detection, and one
real YOLO run on Ultralytics' sample image.

Run from the project folder:
    venv\\Scripts\\python.exe -m tests.test_stage_a
"""

import cv2

from vision import describe
from vision.detector import Detection, Detector
from world_state import WorldState

W, H = 1280, 720  # pretend frame size


def test_position() -> None:
    assert describe.position((0, 0, 200, 100), W) == "to your left"
    assert describe.position((560, 0, 720, 100), W) == "ahead"
    assert describe.position((1100, 0, 1280, 100), W) == "to your right"


def test_nearness() -> None:
    assert describe.nearness((0, 0, 100, 500), H) == "close"         # 69% of height
    assert describe.nearness((0, 0, 100, 150), H) == "a bit farther"  # 21% of height


def test_approaching() -> None:
    world = WorldState()
    # Same chair, box grows from 100x100 to 150x150 (2.25x area) over 0.8 s.
    for t, size in [(0.0, 100), (0.4, 120), (0.8, 150)]:
        chair = Detection(track_id=1, label="chair", confidence=0.9, box=(500, 300, 500 + size, 300 + size))
        world.update([chair], W, H, now=t)
    assert world.snapshot().objects[0].approaching

    # A box that stays the same size is not approaching.
    world = WorldState()
    for t in (0.0, 0.4, 0.8):
        cup = Detection(track_id=2, label="cup", confidence=0.9, box=(100, 100, 200, 200))
        world.update([cup], W, H, now=t)
    assert not world.snapshot().objects[0].approaching


def test_detector_on_sample_image() -> None:
    from ultralytics.utils import ASSETS  # ships with ultralytics, no download

    frame = cv2.imread(str(ASSETS / "bus.jpg"))
    detector = Detector()
    detections = detector.detect(frame)
    labels = [d.label for d in detections]
    print(f"  device={detector.device}, detections={labels}")
    assert "person" in labels, labels


if __name__ == "__main__":
    for test in (test_position, test_nearness, test_approaching, test_detector_on_sample_image):
        test()
        print(f"PASS {test.__name__}")
    print("Stage A smoke test passed.")
