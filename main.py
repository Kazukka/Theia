"""
main.py - Entry point for Theia (Phase 1: camera integration).

Shows the live webcam feed with simple text overlays and an FPS counter.

Controls:
    S         - save the current frame to captured_images/
    Q or ESC  - quit
    Window X  - quit
"""

import os
import time
from datetime import datetime

import cv2

import config
from camera import Camera

# Key codes returned by cv2.waitKey()
KEY_ESC = 27


def print_controls() -> None:
    """Tell the user how to use the program."""
    print(f"=== {config.APP_NAME} - Phase 1: Camera ===")
    print("Controls:")
    print("  S        : save a snapshot")
    print("  Q / ESC  : quit")
    print("  Window X : quit")
    print()


def save_snapshot(frame) -> None:
    """Save a frame as a timestamped JPG inside CAPTURE_DIR."""
    # Create the folder if it doesn't exist yet (no error if it does).
    os.makedirs(config.CAPTURE_DIR, exist_ok=True)

    # A timestamp in the filename means snapshots never overwrite each other.
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    path = os.path.join(config.CAPTURE_DIR, f"theia_{timestamp}.jpg")

    if cv2.imwrite(path, frame):
        print(f"Saved: {path}")
    else:
        print(f"Failed to save image to {path}")


def draw_overlays(frame, fps: float) -> None:
    """Draw the app name, camera status and FPS onto the frame (in place)."""
    font = cv2.FONT_HERSHEY_SIMPLEX
    green = (0, 255, 0)   # OpenCV uses BGR colour order, not RGB
    white = (255, 255, 255)

    cv2.putText(frame, config.APP_NAME, (20, 40), font, 1.2, white, 2)
    cv2.putText(frame, "Camera: ACTIVE", (20, 80), font, 0.8, green, 2)
    cv2.putText(frame, f"FPS: {fps:.1f}", (20, 115), font, 0.8, green, 2)


def main() -> None:
    print_controls()

    camera = None
    try:
        # Opening the camera can raise RuntimeError (see camera_manager.py).
        camera = Camera()

        # Create the window up front so we can detect when it is closed.
        cv2.namedWindow(config.WINDOW_NAME, cv2.WINDOW_NORMAL)

        # For the FPS counter: remember when the previous frame arrived.
        prev_time = time.time()
        fps = 0.0

        while True:
            success, frame = camera.read()
            if not success:
                print("Could not read a frame from the camera. Exiting.")
                break

            # --- FPS calculation ---
            # FPS = 1 / (time between two frames). We smooth it a little
            # (90% old value + 10% new value) so the number doesn't flicker.
            now = time.time()
            elapsed = now - prev_time
            prev_time = now
            if elapsed > 0:
                fps = 0.9 * fps + 0.1 * (1.0 / elapsed)

            # Keep a clean copy for saving, so snapshots don't contain overlays.
            clean_frame = frame.copy()
            draw_overlays(frame, fps)
            cv2.imshow(config.WINDOW_NAME, frame)

            # --- Keyboard input ---
            # waitKey(1) waits 1 ms for a key and also lets the window refresh.
            # "& 0xFF" keeps only the last 8 bits so key codes are consistent.
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), ord("Q"), KEY_ESC):
                break
            if key in (ord("s"), ord("S")):
                save_snapshot(clean_frame)

            # --- Window closed with the X button ---
            # When the window is closed, its VISIBLE property drops below 1.
            if cv2.getWindowProperty(config.WINDOW_NAME, cv2.WND_PROP_VISIBLE) < 1:
                break

    except RuntimeError as error:
        # Friendly message (e.g. no camera found) instead of a long traceback.
        print(f"Error: {error}")

    finally:
        # Runs no matter what happened above: always clean up.
        if camera is not None:
            camera.release()
        cv2.destroyAllWindows()
        print(f"{config.APP_NAME} closed.")


# Only run main() when this file is executed directly (python main.py),
# not when it is imported by another module.
if __name__ == "__main__":
    main()
