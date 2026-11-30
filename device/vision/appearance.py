"""
appearance.py - What colour is someone wearing?

Takes a person's box and names the main colour of their top (chest area)
and, when the whole body is in view, their trousers (leg area). Each pixel
is sorted into a colour name by its hue, saturation and brightness, and the
most common name wins. If no colour clearly dominates (patterns, poor light)
we say nothing rather than guess.

This only describes clothing. It never guesses who someone is, or their
gender or age.
"""

import cv2
import numpy as np

# A colour must cover at least this share of the area to be named.
MIN_SHARE = 0.35


def colour_name(h: int, s: int, v: int) -> str:
    """Name one HSV pixel (OpenCV ranges: h 0-179, s and v 0-255)."""
    if v < 50:
        return "black"
    if s < 40:
        return "white" if v > 190 else "grey"
    if h < 8 or h >= 170:
        return "pink" if s < 120 and v > 170 else "red"
    if h < 22:
        if v < 150:
            return "brown"
        return "beige" if s < 110 else "orange"  # pale warm colours: cream, beige
    if h < 33:
        return "yellow"
    if h < 85:
        return "green"
    if h < 130:
        return "blue"
    if h < 150:
        return "purple"
    return "pink"


def main_colour(frame: np.ndarray, x1: int, y1: int, x2: int, y2: int) -> str | None:
    """The dominant colour name in a region, or None if nothing dominates."""
    region = frame[max(0, y1):y2, max(0, x1):x2]
    if region.size == 0:
        return None
    small = cv2.resize(region, (24, 24), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV).reshape(-1, 3)
    names, counts = np.unique([colour_name(*p) for p in hsv], return_counts=True)
    best = counts.argmax()
    if counts[best] / counts.sum() < MIN_SHARE:
        return None
    return str(names[best])


def clothing(frame: np.ndarray, box: tuple[int, int, int, int]) -> str | None:
    """e.g. "in a red top and blue trousers", "in a red top", or None."""
    x1, y1, x2, y2 = box
    w, h = x2 - x1, y2 - y1
    if w < 20 or h < 40:
        return None  # too small to tell
    # Chest: the middle of the box, a fifth to under half way down.
    top = main_colour(frame, x1 + int(w * 0.3), y1 + int(h * 0.2),
                      x1 + int(w * 0.7), y1 + int(h * 0.45))
    # Legs: only when the box is tall enough to contain a whole body
    # (at a desk the lower box is usually the desk, not trousers).
    bottom = None
    if h >= 1.8 * w:
        bottom = main_colour(frame, x1 + int(w * 0.3), y1 + int(h * 0.6),
                             x1 + int(w * 0.7), y1 + int(h * 0.85))
    if top and bottom:
        return f"in {_a(top)} top and {bottom} trousers"
    if top:
        return f"in {_a(top)} top"
    return None


def _a(word: str) -> str:
    return ("an " if word[0] in "aeiou" else "a ") + word
