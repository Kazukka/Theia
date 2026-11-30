"""
main.py - Entry point for Theia.

Stage A: live webcam feed with object detection, tracking and rough depth.
Each object is drawn with its label, track ID, position and nearness, and a
top-down panel next to the image shows where things are around the user.

Controls:
    S         - save the current frame to captured_images/
    Q or ESC  - quit
    Window X  - quit
"""

import os
import time
from datetime import datetime

import cv2
import numpy as np

import config
from camera import Camera
from display.topdown import GREEN, WHITE, draw_topdown, urgency_colour
from vision.detector import Detector
from world_state import Scene, WorldState

# Key codes returned by cv2.waitKey()
KEY_ESC = 27


def print_controls() -> None:
    """Tell the user how to use the program."""
    print(f"=== {config.APP_NAME} - Stage A: object detection ===")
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


def draw_overlays(frame, fps: float, device: str, depth_on: bool) -> None:
    """Draw the app name, device, depth status and FPS onto the frame (in place)."""
    font = cv2.FONT_HERSHEY_SIMPLEX
    # Darken the corner behind the text so it stays readable over boxes.
    corner = frame[:165, :280]
    corner[:] = (corner * 0.4).astype(corner.dtype)
    cv2.putText(frame, config.APP_NAME, (20, 40), font, 1.2, WHITE, 2)
    cv2.putText(frame, f"Detection: {device.upper()}", (20, 80), font, 0.8, GREEN, 2)
    cv2.putText(frame, f"Depth: {'on' if depth_on else 'off'}", (20, 115), font, 0.8, GREEN, 2)
    cv2.putText(frame, f"FPS: {fps:.1f}", (20, 150), font, 0.8, GREEN, 2)


def draw_scene(frame, scene: Scene) -> None:
    """Draw a box and a short label for every object in the scene.

    Colour shows urgency: red = approaching, orange = close, green = other.
    """
    font = cv2.FONT_HERSHEY_SIMPLEX
    for obj in scene.objects:
        colour = urgency_colour(obj)
        x1, y1, x2, y2 = obj.box
        cv2.rectangle(frame, (x1, y1), (x2, y2), colour, 2)

        tag = obj.label if obj.track_id is None else f"{obj.label} #{obj.track_id}"
        text = f"{tag} | {obj.position} | {obj.nearness}"
        if obj.approaching:
            text += " | approaching"
        # Keep the label inside the frame when the box touches an edge.
        (text_width, _), _ = cv2.getTextSize(text, font, 0.6, 2)
        x = max(0, min(x1, frame.shape[1] - text_width - 5))
        cv2.putText(frame, text, (x, max(20, y1 - 8)), font, 0.6, colour, 2)


def main() -> None:
    print_controls()

    camera = None
    try:
        # Opening the camera can raise RuntimeError (see camera_manager.py).
        camera = Camera()

        print("Loading the detection model...")
        detector = Detector()
        print(f"Detection running on: {detector.device}")

        depth = None
        if config.DEPTH_ENABLED:
            print("Loading the depth model...")
            # Imported here so the app still starts without depth installed
            # when DEPTH_ENABLED is False.
            from vision.depth import DepthEstimator
            depth = DepthEstimator(detector.device)
        closeness_map = None  # latest depth result, reused between depth runs

        world = WorldState()

        # Create the window up front so we can detect when it is closed.
        cv2.namedWindow(config.WINDOW_NAME, cv2.WINDOW_NORMAL)

        # For the FPS counter: remember when the previous frame arrived.
        prev_time = time.time()
        fps = 0.0
        frame_count = 0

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

            # --- Detection ---
            # Only every Nth frame, to keep the window smooth. On the frames
            # in between we draw the last known scene.
            if depth is not None and frame_count % config.DEPTH_EVERY_N_FRAMES == 0:
                closeness_map = depth.estimate(frame)
            if frame_count % config.DETECT_EVERY_N_FRAMES == 0:
                height, width = frame.shape[:2]
                world.update(detector.detect(frame), width, height, closeness_map)
            frame_count += 1

            # Keep a clean copy for saving, so snapshots don't contain overlays.
            clean_frame = frame.copy()
            scene = world.snapshot()
            draw_scene(frame, scene)
            draw_overlays(frame, fps, detector.device, depth is not None)
            # Camera image on the left, top-down panel on the right.
            view = np.hstack([frame, draw_topdown(scene, frame.shape[0])])
            cv2.imshow(config.WINDOW_NAME, view)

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
