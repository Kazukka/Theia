"""
topdown.py - A bird's-eye view of the scene, drawn next to the camera image.

The user is the dot at the bottom. The fan above them is what the camera
sees: objects on the left of the image are drawn to the left, and nearer
objects (by depth) are drawn closer to the user. Like the car display, it is
a picture of where things are, not a measurement: there are no metres on it.
"""

import math

import cv2
import numpy as np

import config
from world_state import Scene

# OpenCV uses BGR colour order, not RGB.
GREEN = (0, 255, 0)
ORANGE = (0, 165, 255)
RED = (0, 0, 255)
WHITE = (255, 255, 255)
GREY = (90, 90, 90)
BACKGROUND = (28, 28, 28)

MARGIN = 30          # pixels kept free around the fan
HEADER = 60          # space at the top for the title
NEAREST = 0.1        # nearest objects are drawn this fraction of the way out


def urgency_colour(obj) -> tuple[int, int, int]:
    """Red = approaching, orange = close, green = everything else."""
    if obj.approaching:
        return RED
    if obj.nearness == "close":
        return ORANGE
    return GREEN


def fan_geometry(width: int, height: int) -> tuple[tuple[int, int], float, float, float]:
    """The user's position, the fan's sideways and forward size, and half the view angle.

    The fan is stretched to fill the panel (sideways and forward are scaled
    separately), since the panel is narrow and tall.
    """
    half_fov = math.radians(config.CAMERA_FOV_DEG / 2)
    user = (width // 2, height - MARGIN)
    side = (width / 2 - MARGIN) / math.sin(half_fov)
    forward = height - MARGIN - HEADER
    return user, side, forward, half_fov


def map_point(offset: float, closeness: float, width: int, height: int) -> tuple[int, int]:
    """Where an object goes on the panel.

    offset: -1 (left edge of the image) .. 1 (right edge)
    closeness: 0 (far) .. 1 (near)
    """
    user, side, forward, half_fov = fan_geometry(width, height)
    angle = offset * half_fov                       # 0 = straight ahead
    distance = NEAREST + (1 - closeness) * (1 - NEAREST)  # 0..1 of the fan
    x = user[0] + distance * side * math.sin(angle)
    y = user[1] - distance * forward * math.cos(angle)
    return int(round(x)), int(round(y))


def _closeness_or_guess(obj, frame_height: int) -> float:
    """Depth closeness, or a guess from box height when depth is off."""
    if obj.closeness is not None:
        return obj.closeness
    box_height = obj.box[3] - obj.box[1]
    return min(1.0, box_height / (frame_height * config.CLOSE_HEIGHT_RATIO))


def draw_topdown(scene: Scene, frame_height: int) -> np.ndarray:
    """Return a new panel image (frame_height tall) showing the scene from above."""
    width = config.TOPDOWN_WIDTH
    panel = np.full((frame_height, width, 3), BACKGROUND, dtype=np.uint8)
    user, side, forward, half_fov = fan_geometry(width, frame_height)
    font = cv2.FONT_HERSHEY_SIMPLEX

    # --- The fan: edges of the camera view, and the left/ahead/right split ---
    for offset in (-1, -1 / 3, 1 / 3, 1):
        cv2.line(panel, user, map_point(offset, 0, width, frame_height), GREY, 1)
    # The ring where depth starts to count as "close".
    close = NEAREST + (1 - config.DEPTH_CLOSE) * (1 - NEAREST)
    axes = (int(close * side), int(close * forward))
    start = -90 - math.degrees(half_fov)
    end = -90 + math.degrees(half_fov)
    cv2.ellipse(panel, user, axes, 0, start, end, GREY, 1)
    cv2.circle(panel, user, 8, WHITE, -1)

    cv2.putText(panel, "Top view", (10, 25), font, 0.6, WHITE, 1)
    cv2.putText(panel, "relative, not to scale", (10, 45), font, 0.4, GREY, 1)

    # --- Objects: far ones first, so near ones are drawn on top ---
    objects = sorted(scene.objects, key=lambda o: _closeness_or_guess(o, frame_height))
    for obj in objects:
        point = map_point(obj.offset, _closeness_or_guess(obj, frame_height),
                          width, frame_height)
        colour = urgency_colour(obj)
        cv2.circle(panel, point, 9, colour, -1)
        cv2.putText(panel, obj.label, (point[0] + 12, point[1] + 5), font, 0.45, colour, 1)

    return panel
