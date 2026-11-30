"""
Smoke test for the Stage A upgrade: YOLO26s, depth, smoothing and the
top-down panel. Also prints how long one frame takes.

Run from the device folder:
    venv\\Scripts\\python.exe -m tests.test_stage_a_plus
"""

import time

import cv2
import numpy as np

import config
from display.topdown import draw_topdown, map_point
from vision import describe
from vision.detector import Detection, Detector
from world_state import WorldState

W, H = 1280, 720


def test_offset() -> None:
    assert describe.offset((0, 0, 0, 10), W) == -1
    assert describe.offset((600, 0, 680, 10), W) == 0
    assert describe.offset((W, 0, W, 10), W) == 1


def test_nearness_with_depth() -> None:
    small_box = (0, 0, 100, 180)  # 25% of frame height
    tiny_box = (0, 0, 100, 50)    # 7% of frame height
    assert describe.nearness(small_box, H, closeness=0.9) == "close"
    assert describe.nearness(small_box, H, closeness=0.3) == "a bit farther"
    # Depth alone can't make a tiny box "close" (see DEPTH_MIN_HEIGHT_RATIO).
    assert describe.nearness(tiny_box, H, closeness=0.9) == "a bit farther"


def test_box_closeness() -> None:
    depth_map = np.zeros((H, W), dtype=np.float32)
    depth_map[200:400, 200:400] = 0.8          # a near object
    assert describe.box_closeness(depth_map, (200, 200, 400, 400)) == np.float32(0.8)
    assert describe.box_closeness(depth_map, (800, 200, 900, 300)) == 0.0


def test_smoothing() -> None:
    world = WorldState()
    world.update([Detection(1, "chair", 0.9, (0, 0, 100, 100))], W, H, now=0.0)
    world.update([Detection(1, "chair", 0.9, (100, 0, 200, 100))], W, H, now=0.1)
    # The box jumped 100 px; the drawn box moves only part of the way.
    x1 = world.snapshot().objects[0].box[0]
    assert x1 == round(100 * config.SMOOTHING), x1


def test_map_point() -> None:
    width, height = config.TOPDOWN_WIDTH, H
    near_ahead = map_point(0, 1, width, height)
    far_ahead = map_point(0, 0, width, height)
    left = map_point(-1, 0.5, width, height)
    right = map_point(1, 0.5, width, height)
    assert near_ahead[0] == far_ahead[0] == width // 2   # straight ahead = centre
    assert near_ahead[1] > far_ahead[1]                   # near = lower, by the user
    assert left[0] < width // 2 < right[0]


def test_full_pipeline_on_sample_image() -> None:
    from ultralytics.utils import ASSETS  # ships with ultralytics, no download

    from vision.depth import DepthEstimator

    frame = cv2.resize(cv2.imread(str(ASSETS / "bus.jpg")), (W, H))
    detector = Detector()
    depth = DepthEstimator(detector.device)
    world = WorldState()

    # Warm-up run (first CUDA calls are slow), then time a few frames.
    world.update(detector.detect(frame), W, H, depth.estimate(frame))
    runs = 10
    start = time.perf_counter()
    for _ in range(runs):
        closeness_map = depth.estimate(frame)
        world.update(detector.detect(frame), W, H, closeness_map)
        panel = draw_topdown(world.snapshot(), H)
    ms = (time.perf_counter() - start) * 1000 / runs

    scene = world.snapshot()
    labels = [o.label for o in scene.objects]
    print(f"  model={config.MODEL_PATH.rsplit(chr(92), 1)[-1]}, device={detector.device}, "
          f"detections={labels}")
    print(f"  detect + depth + panel: {ms:.0f} ms per frame "
          f"(depth runs every {config.DEPTH_EVERY_N_FRAMES} frames in the app)")
    assert "person" in labels, labels
    assert all(o.closeness is not None and 0 <= o.closeness <= 1 for o in scene.objects)
    assert panel.shape == (H, config.TOPDOWN_WIDTH, 3)


if __name__ == "__main__":
    for test in (test_offset, test_nearness_with_depth, test_box_closeness,
                 test_smoothing, test_map_point, test_full_pipeline_on_sample_image):
        test()
        print(f"PASS {test.__name__}")
    print("Stage A upgrade smoke test passed.")
