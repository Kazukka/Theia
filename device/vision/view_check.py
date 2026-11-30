"""
view_check.py - Is the camera image usable at all?

  "dark":    mean brightness is very low (lights off, lens fully covered)
  "blocked": not dark, but almost no detail (a finger or paper over the lens,
             camera pressed against something)
  "ok":      otherwise
"""

import cv2
import numpy as np

import config


def check_view(frame: np.ndarray) -> str:
    # A small greyscale copy is plenty for brightness, and much faster.
    grey = cv2.cvtColor(cv2.resize(frame, (160, 90)), cv2.COLOR_BGR2GRAY)
    if grey.mean() < config.DARK_LEVEL:
        return "dark"
    if grey.std() < config.BLOCKED_SPREAD:
        return "blocked"
    return "ok"
