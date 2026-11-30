"""
describe.py - Turns a bounding box into words a person can use.

Pure functions, no state and no model, so they are easy to test and explain.
Stage B will add full sentences here; Stage A only needs position and nearness.
"""

import numpy as np

import config

Box = tuple[int, int, int, int]  # x1, y1, x2, y2 in pixels


def position(box: Box, frame_width: int) -> str:
    """Which third of the frame the box centre is in."""
    centre_x = (box[0] + box[2]) / 2
    if centre_x < frame_width / 3:
        return "to your left"
    if centre_x > frame_width * 2 / 3:
        return "to your right"
    return "ahead"


def offset(box: Box, frame_width: int) -> float:
    """Box centre from -1 (left edge) through 0 (middle) to 1 (right edge)."""
    centre_x = (box[0] + box[2]) / 2
    return 2 * centre_x / frame_width - 1


def nearness(box: Box, frame_height: int, closeness: float | None = None) -> str:
    """Rough nearness from box height, helped by depth when we have it.

    A box that fills a lot of the frame is usually close. Depth also catches
    close objects with small boxes (e.g. the corner of a table). Both are
    guesses, which is why Theia never says a distance in metres.
    """
    height_ratio = (box[3] - box[1]) / frame_height
    if height_ratio >= config.CLOSE_HEIGHT_RATIO:
        return "close"
    if (closeness is not None and closeness >= config.DEPTH_CLOSE
            and height_ratio >= config.DEPTH_MIN_HEIGHT_RATIO):
        return "close"
    return "a bit farther"


def area(box: Box) -> int:
    """Box area in pixels, used to tell if something is approaching."""
    return max(0, box[2] - box[0]) * max(0, box[3] - box[1])


def box_closeness(closeness_map: np.ndarray, box: Box) -> float:
    """Median closeness inside the middle of the box.

    Only the middle half of the box is used, because the edges of a box
    usually contain background (the wall behind a chair).
    """
    x1, y1, x2, y2 = box
    w, h = x2 - x1, y2 - y1
    region = closeness_map[y1 + h // 4: y2 - h // 4, x1 + w // 4: x2 - w // 4]
    if region.size == 0:
        region = closeness_map[y1:y2, x1:x2]
    if region.size == 0:
        return 0.0
    return float(np.median(region))
