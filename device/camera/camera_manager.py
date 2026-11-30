"""
camera_manager.py - Opens the webcam and hands out frames.

This module ONLY deals with the camera hardware. It does not show windows or
draw anything. Keeping display code out means the same Camera class can be
used later as the frame source for object detection (YOLO) in Phase 2.
"""

import cv2
import numpy as np

import config


class Camera:
    """A small wrapper around cv2.VideoCapture.

    Usage:
        with Camera() as cam:
            success, frame = cam.read()
    """

    def __init__(
        self,
        index: int = config.CAMERA_INDEX,
        width: int = config.FRAME_WIDTH,
        height: int = config.FRAME_HEIGHT,
    ) -> None:
        self.index = index

        # --- Step 1: try the DirectShow backend first ---
        # On Windows, DirectShow (CAP_DSHOW) usually opens the webcam faster
        # and handles resolution changes more reliably than the default backend.
        self.cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)

        # --- Step 2: fall back to OpenCV's default backend if that failed ---
        if not self.cap.isOpened():
            self.cap.release()
            self.cap = cv2.VideoCapture(index)

        # --- Step 3: give up with a friendly, helpful message ---
        if not self.cap.isOpened():
            self.cap.release()
            raise RuntimeError(
                f"Could not open camera at index {index}.\n"
                "Things to check:\n"
                "  1. Windows Settings > Privacy & security > Camera: make sure\n"
                "     'Camera access' and 'Let desktop apps access your camera' are ON.\n"
                "  2. Close other apps that might be using the camera (Zoom, Teams, etc.).\n"
                "  3. Try another camera: set CAMERA_INDEX = 1 in config.py."
            )

        # --- Step 4: ask for the resolution from config ---
        # The camera may not support this exact size; it will pick the closest.
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)

    def read(self) -> tuple[bool, np.ndarray | None]:
        """Grab one frame.

        Returns (success, frame). If success is False, frame is None,
        e.g. when the camera was unplugged.
        """
        success, frame = self.cap.read()
        # Flip here, not only in the display, so detection and the
        # left/right words use the same image the user sees.
        if success and config.FLIP_HORIZONTAL:
            frame = cv2.flip(frame, 1)  # 1 = flip around the vertical axis
        return success, frame

    def release(self) -> None:
        """Free the camera so other programs (or a later run) can use it."""
        if self.cap is not None:
            self.cap.release()

    # --- Context manager support ---
    # These two methods make "with Camera() as cam:" work. Python calls
    # __exit__ automatically when the with-block ends, even if an error
    # happened inside it, so the camera is always released.
    def __enter__(self) -> "Camera":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.release()
