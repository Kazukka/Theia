"""
main.py - Entry point for Theia (desktop mode).

Stage A: live webcam feed with object detection, tracking and rough depth,
with a top-down panel next to the image.
Stage B: Theia speaks. It greets the user, describes new objects once, warns
about hazards (interrupting other speech), says when it can't see (camera
lost, too dark, lens covered) and says goodbye on quit.
Stage C: hold Space to talk to Theia.
Stage D: Theia answers like a friend, using the camera image (online brain,
with offline answers when there's no internet or API key).

Controls:
    Space     - hold to talk, release when done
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
from alerts.announcer import Announcer
from alerts.view_monitor import ViewMonitor
from camera import Camera
from conversation.companion import Companion
from display.topdown import GREEN, RED, WHITE, draw_topdown, urgency_colour
from listening.listener import Listener
from listening.transcriber import Transcriber
from persona import persona
from vision.detector import Detector
from vision.view_check import check_view
from voice.engines import load_engine
from voice.speaker import Speaker
from world_state import Scene, WorldState

# Key codes returned by cv2.waitKey()
KEY_ESC = 27


def print_controls() -> None:
    """Tell the user how to use the program."""
    print(f"=== {config.APP_NAME} - Stage D: conversation ===")
    print("Controls:")
    print("  Space    : hold to talk (Theia window must be in front)")
    print("  S        : save a snapshot")
    print("  Q / ESC  : quit")
    print("  Window X : quit")
    print()


def save_snapshot(frame) -> None:
    """Save a frame as a timestamped JPG inside CAPTURE_DIR."""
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


def draw_caption(frame, text: str) -> None:
    """Show what Theia last said along the bottom of the frame."""
    if not text:
        return
    height = frame.shape[0]
    strip = frame[height - 50:]
    strip[:] = (strip * 0.3).astype(strip.dtype)
    font = cv2.FONT_HERSHEY_SIMPLEX
    caption = f"Theia: {text}"
    # Shorten long sentences to fit the window, ending with "...".
    while cv2.getTextSize(caption, font, 0.7, 2)[0][0] > frame.shape[1] - 40:
        caption = caption[:-4] + "..."
    cv2.putText(frame, caption, (20, height - 18), font, 0.7, WHITE, 2)


def draw_listening(frame, listener: Listener, companion: Companion) -> None:
    """A red "Listening" badge while the talk key is held, "Thinking" while working out a reply."""
    if listener.recorder.recording:
        label = "Listening..."
    elif listener.busy or companion.thinking:
        label = "Thinking..."
    else:
        return
    x = frame.shape[1] - 260
    cv2.rectangle(frame, (x, 15), (x + 240, 60), RED, -1)
    cv2.putText(frame, label, (x + 15, 48), cv2.FONT_HERSHEY_SIMPLEX, 0.9, WHITE, 2)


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


def start_voice() -> Speaker:
    """Load a voice, prepare the warnings, and start the speech threads."""
    print("Loading the voice...")
    engine = load_engine()
    print(f"Voice: {engine.name}")
    speaker = Speaker(engine)
    started = time.perf_counter()
    print("Preparing warnings (slow only the first time, then loaded from voice_cache/)...")
    speaker.prepare(persona.fixed_phrases())
    print(f"  {len(speaker.cache)} warnings ready in {time.perf_counter() - started:.1f} s")
    speaker.start()
    return speaker


def reconnect_camera(speaker: Speaker) -> Camera | None:
    """Try to reopen the camera for CAMERA_RETRY_S seconds, telling the user."""
    speaker.alert(persona.CAMERA_LOST)
    print("Camera lost. Trying to reconnect...")
    end = time.monotonic() + config.CAMERA_RETRY_S
    while time.monotonic() < end:
        try:
            camera = Camera()
            ok, _ = camera.read()
            if ok:
                speaker.alert(persona.CAMERA_BACK)
                print("Camera reconnected.")
                return camera
            camera.release()
        except RuntimeError:
            pass
        time.sleep(1.0)
    return None


def main() -> None:
    print_controls()

    speaker = start_voice()
    speaker.say(persona.greeting(config.USER_NAME, datetime.now()))

    print("Loading speech recognition...")
    transcriber = Transcriber()
    print(f"Listening with Whisper {transcriber.model_name} on {transcriber.device}")
    companion = Companion(speaker)
    if companion.online:
        model = config.LOCAL_MODEL if config.BRAIN == "local" else config.BRAIN_MODEL
        print(f"Conversation: {config.BRAIN} brain ({model})")
        if config.BRAIN == "local":
            print("Loading the local brain into memory...")
            try:
                companion.brain.warm_up()
            except Exception as error:  # the first question will just be slower
                print(f"Could not preload the local brain: {error}")
    else:
        print(f"Conversation: offline answers only ({companion.offline_reason})")
    listener = Listener(transcriber, speaker, on_start=companion.cancel)

    camera = None
    try:
        try:
            camera = Camera()
        except RuntimeError:
            speaker.alert(persona.CAMERA_UNAVAILABLE)
            raise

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
        announcer = Announcer()
        view = ViewMonitor()

        # Create the window up front so we can detect when it is closed.
        cv2.namedWindow(config.WINDOW_NAME, cv2.WINDOW_NORMAL)
        listener.start()

        prev_time = time.time()
        fps = 0.0
        frame_count = 0

        while True:
            success, frame = camera.read()
            if not success:
                camera.release()
                camera = reconnect_camera(speaker)
                if camera is None:
                    speaker.alert(persona.CAMERA_GAVE_UP)
                    print("Could not get the camera back. Exiting.")
                    break
                continue

            # --- FPS calculation (smoothed so the number doesn't flicker) ---
            now = time.time()
            elapsed = now - prev_time
            prev_time = now
            if elapsed > 0:
                fps = 0.9 * fps + 0.1 * (1.0 / elapsed)

            # --- Can we see at all? ---
            message = view.update(check_view(frame))
            if message:
                print(f"Theia: {message}")
                speaker.alert(message)

            # --- Detection and depth ---
            if depth is not None and frame_count % config.DEPTH_EVERY_N_FRAMES == 0:
                closeness_map = depth.estimate(frame)
            if frame_count % config.DETECT_EVERY_N_FRAMES == 0:
                height, width = frame.shape[:2]
                world.update(detector.detect(frame), width, height, closeness_map, frame=frame)
            frame_count += 1
            scene = world.snapshot()

            # --- Speech: only describe the scene while the view is usable ---
            if view.can_see:
                for utterance in announcer.update(scene):
                    print(f"Theia: {utterance.text}")
                    if utterance.hazard:
                        speaker.alert(utterance.text)   # hazards always get through
                    elif not listener.busy:
                        speaker.say(utterance.text)     # don't talk over the user

            # --- The user spoke ---
            for heard in listener.heard():
                print(f"You said ({heard.lang}, {heard.seconds:.2f} s): {heard.text!r}")
                companion.respond(heard.text, heard.lang, frame, scene)  # before overlays are drawn

            # --- Display ---
            # Keep a clean copy for saving, so snapshots don't contain overlays.
            clean_frame = frame.copy()
            draw_scene(frame, scene)
            draw_overlays(frame, fps, detector.device, depth is not None)
            draw_caption(frame, speaker.last_text)
            draw_listening(frame, listener, companion)
            # Camera image on the left, top-down panel on the right.
            view_image = np.hstack([frame, draw_topdown(scene, frame.shape[0])])
            cv2.imshow(config.WINDOW_NAME, view_image)

            # --- Keyboard input ---
            # waitKey(1) waits 1 ms for a key and also lets the window refresh.
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), ord("Q"), KEY_ESC):
                break
            if key in (ord("s"), ord("S")):
                save_snapshot(clean_frame)

            # --- Window closed with the X button ---
            if cv2.getWindowProperty(config.WINDOW_NAME, cv2.WND_PROP_VISIBLE) < 1:
                break

    except RuntimeError as error:
        # Friendly message (e.g. no camera found) instead of a long traceback.
        print(f"Error: {error}")

    finally:
        # Runs no matter what happened above: always clean up.
        if camera is not None:
            camera.release()
        listener.close()
        cv2.destroyAllWindows()
        # Let any warning finish, then say goodbye and wait for it to be heard.
        speaker.wait_until_idle(timeout=8)
        speaker.say(persona.goodbye(config.USER_NAME, datetime.now()))
        speaker.wait_until_idle(timeout=8)
        speaker.close()
        print(f"{config.APP_NAME} closed.")


# Only run main() when this file is executed directly (python main.py),
# not when it is imported by another module.
if __name__ == "__main__":
    main()
