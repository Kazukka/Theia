"""
config.py - Central settings for Theia.

Every adjustable value lives here so we never have to hunt through the code
to change a setting. Other modules import from this file, e.g.:
    import config
    print(config.CAMERA_INDEX)
"""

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

# ---------------- Storage ----------------
# Folder where images saved with the 'S' key are stored.
# It is created automatically the first time an image is saved.
CAPTURE_DIR = "captured_images"
