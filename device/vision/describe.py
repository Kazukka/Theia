"""
describe.py - Turns a bounding box into words a person can use.

Pure functions, no state and no model, so they are easy to test and explain.
Stage B will add full sentences here; Stage A only needs position and nearness.
"""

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


def nearness(box: Box, frame_height: int) -> str:
    """Rough nearness from how much of the frame height the box fills.

    A box that fills a lot of the frame is usually close. This is a guess,
    which is why Theia never says a distance in metres.
    """
    box_height = box[3] - box[1]
    if box_height >= frame_height * config.CLOSE_HEIGHT_RATIO:
        return "close"
    return "a bit farther"


def area(box: Box) -> int:
    """Box area in pixels, used to tell if something is approaching."""
    return max(0, box[2] - box[0]) * max(0, box[3] - box[1])
