"""
config.py - Central settings for Theia.

Every adjustable value lives here so we never have to hunt through the code
to change a setting. Other modules import from this file, e.g.:
    import config
    print(config.CAMERA_INDEX)
"""

import os

# Folder that holds this file (device/). File paths below are built from it,
# so the app finds its model and folders whatever directory it is started from.
APP_DIR = os.path.dirname(os.path.abspath(__file__))

# ---------------- Application ----------------
APP_NAME = "Theia"                          # Shown as an overlay on the video feed
WINDOW_NAME = "Theia - Visual Companion"    # Title of the OpenCV display window

# ---------------- Camera ----------------
# Which camera to use. 0 is normally the built-in laptop webcam.
# If that fails (or picks the wrong camera), try 1.
CAMERA_INDEX = 0

# Requested resolution. The camera may not support it exactly; OpenCV then
# picks the closest resolution the camera does support.
FRAME_WIDTH = 1280
FRAME_HEIGHT = 720

# This laptop's webcam gives a mirrored image, so flip it left-right.
# Set to False for a camera that is not mirrored.
FLIP_HORIZONTAL = True

# ---------------- Storage ----------------
# Folder where images saved with the 'S' key are stored.
# It is created automatically the first time an image is saved.
CAPTURE_DIR = os.path.join(APP_DIR, "captured_images")

# ---------------- Object detection ----------------
# YOLO26 nano: the smallest current Ultralytics model. Downloaded once on the
# first run (a few MB), then loaded from disk, so detection works offline.
MODEL_PATH = os.path.join(APP_DIR, "yolo26n.pt")

# "auto" uses the GPU if PyTorch can see one, otherwise the CPU.
# Set to "cpu" to force CPU, or "cuda" to require the GPU.
DEVICE = "auto"

# Detections below this confidence are ignored. Higher = fewer false alarms,
# but more missed objects.
CONFIDENCE_THRESHOLD = 0.45

# Run YOLO on every Nth camera frame. 1 = every frame. On the RTX 2050 one
# detection takes ~18 ms, so every frame is fine. Raise it (e.g. 3) on CPU if
# the video window stutters; boxes from the last detection are drawn in between.
DETECT_EVERY_N_FRAMES = 1

# Only these COCO classes are reported; everything else is dropped.
# "door" is not a COCO class, so YOLO26n cannot detect doors.
USEFUL_CLASSES = [
    "person", "chair", "couch", "bed", "dining table",
    "bicycle", "motorcycle", "car", "bus", "truck",
    "dog", "cat", "bottle", "cup", "laptop",
    "backpack", "handbag", "suitcase", "potted plant", "tv",
]

# ---------------- Scene description ----------------
# A box taller than this fraction of the frame height counts as "close".
# We never claim an exact distance: a box's size depends on the object's real
# size too, so this is only a rough "close" / "a bit farther" split.
CLOSE_HEIGHT_RATIO = 0.5

# "Approaching" = the box area grew by at least APPROACH_GROWTH times
# within the last APPROACH_WINDOW_S seconds.
APPROACH_WINDOW_S = 1.0
APPROACH_GROWTH = 1.3

# A tracked object that hasn't been seen for this long is forgotten.
TRACK_FORGET_S = 3.0
