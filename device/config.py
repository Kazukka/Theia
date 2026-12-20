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

# Horizontal view angle of the camera, used only to draw the top-down panel.
# Most laptop webcams are about 70 degrees.
CAMERA_FOV_DEG = 70

# Width in pixels of the top-down panel shown next to the camera image.
TOPDOWN_WIDTH = 360

# ---------------- Storage ----------------
# Folder where images saved with the 'S' key are stored.
# It is created automatically the first time an image is saved.
CAPTURE_DIR = os.path.join(APP_DIR, "captured_images")

# ---------------- Object detection ----------------
# Downloaded models live here (not in git).
MODELS_DIR = os.path.join(APP_DIR, "models")

# YOLOE-26s: an open-vocabulary detector. It finds whatever is listed in
# vision/vocabulary.py (about 160 things, including doors and stairs).
# `python -m vision.prepare_vocabulary` builds MODEL_PATH from the base model
# and the list once, so the app never needs the internet for detection.
YOLOE_BASE = "yoloe-26s-seg.pt"
MODEL_PATH = os.path.join(MODELS_DIR, "yoloe-26s-theia.pt")

# "auto" uses the GPU if PyTorch can see one, otherwise the CPU.
# Set to "cpu" to force CPU, or "cuda" to require the GPU.
DEVICE = "auto"

# Detections below this confidence are ignored. Higher = fewer false alarms,
# but more missed objects.
CONFIDENCE_THRESHOLD = 0.45

# Run YOLO on every Nth camera frame. 1 = every frame. On the RTX 2050 one
# detection takes ~25 ms, so every frame is fine. Raise it (e.g. 3) on CPU if
# the video window stutters; boxes from the last detection are drawn in between.
DETECT_EVERY_N_FRAMES = 1


# ---------------- Depth ----------------
# Depth Anything V2 Small gives relative depth (nearer / farther), not metres.
# Downloaded once from Hugging Face (about 100 MB), then used offline.
DEPTH_ENABLED = True
DEPTH_MODEL = "depth-anything/Depth-Anything-V2-Small-hf"

# Height the frame is shrunk to before the depth model (multiple of 14).
# 252 takes ~20 ms on the RTX 2050; 364 is sharper but ~27 ms.
DEPTH_INPUT_HEIGHT = 252

# Depth changes slowly, so it doesn't need every frame.
DEPTH_EVERY_N_FRAMES = 2

# ---------------- Scene description ----------------
# A box taller than this fraction of the frame height counts as "close".
# We never claim an exact distance: a box's size depends on the object's real
# size too, so this is only a rough "close" / "a bit farther" split.
CLOSE_HEIGHT_RATIO = 0.5

# With depth: an object also counts as "close" when its closeness (0..1) is
# at least DEPTH_CLOSE and its box is at least DEPTH_MIN_HEIGHT_RATIO of the
# frame height. Depth is scaled per frame, so the nearest thing in an empty
# room always looks near; the height check stops that from becoming "close".
DEPTH_CLOSE = 0.7
DEPTH_MIN_HEIGHT_RATIO = 0.2

# Smoothing for the drawn boxes and closeness: 0 = frozen, 1 = no smoothing.
# Lower values stop the boxes jittering but make them lag a little.
SMOOTHING = 0.5

# "Approaching" = the box area grew by at least APPROACH_GROWTH times
# within the last APPROACH_WINDOW_S seconds.
APPROACH_WINDOW_S = 1.0
APPROACH_GROWTH = 1.3

# A tracked object that hasn't been seen for this long is forgotten.
TRACK_FORGET_S = 3.0

# ---------------- Persona ----------------
# The name Theia greets you with.
USER_NAME = "Ankit"

# ---------------- Voice ----------------
# Engines are tried in this order; the first one that loads is used.
# "kokoro" = Kokoro-82M (best quality), "piper" = Piper (fast), "pyttsx3" =
# the voice built into Windows (always available, most robotic).
TTS_ENGINES = ["kokoro", "piper", "pyttsx3"]

KOKORO_MODEL = os.path.join(MODELS_DIR, "kokoro-v1.0.int8.onnx")
KOKORO_VOICES = os.path.join(MODELS_DIR, "voices-v1.0.bin")
# Voice for each language Theia speaks: (Kokoro voice, Kokoro language code,
# Piper voice file). All female. Stage D replies in the user's language.
VOICES = {
    "en": ("af_heart", "en-us", os.path.join(MODELS_DIR, "en_US-hfc_female-medium.onnx")),
    "hi": ("hf_alpha", "hi", os.path.join(MODELS_DIR, "hi_IN-priyamvada-medium.onnx")),
}
# The Windows voice used when neither Kokoro nor Piper loads.
WINDOWS_VOICE = "Zira"
SPEECH_SPEED = 1.0                  # 1.0 = normal; Kokoro and Piper only

# Hazard phrases are generated once and stored here, so they play at once.
VOICE_CACHE_DIR = os.path.join(APP_DIR, "voice_cache")

# ---------------- Announcements ----------------
# Quiet by default: Theia only speaks up on its own when something could hurt
# you (and when it can't see). False = no "I can see a chair" descriptions;
# detection, tracking and depth keep running, and questions are answered.
# True = also describe each new thing once, as before.
ANNOUNCE_NEW_OBJECTS = False
# "Tell me when you see a bus": Theia keeps looking this long, then gives up.
WATCH_TIMEOUT_S = 600.0
# Minimum gap between two ordinary announcements (hazards ignore this).
ANNOUNCE_GAP_S = 2.5
# The same kind of object ("chair") isn't announced again within this time,
# even if the tracker gives it a new ID.
SAME_KIND_COOLDOWN_S = 20.0
# The same tracked object doesn't trigger another hazard warning within this time.
HAZARD_COOLDOWN_S = 6.0
# "Close in front of you" for the same kind of thing (e.g. a person standing
# still) repeats at most this often, even if the tracker loses and re-finds it.
CLOSE_REPEAT_S = 30.0
# Only announce an object once it has been tracked for this long, so a
# one-frame false detection isn't spoken.
CONFIRM_S = 0.6

# ---------------- View check ----------------
# Mean brightness (0-255) below this = too dark to see.
DARK_LEVEL = 35
# Brightness spread below this (but not dark) = lens covered or blocked.
BLOCKED_SPREAD = 12
# The view must be bad (or good again) for this long before Theia says so.
VIEW_PROBLEM_S = 1.5
# Seconds Theia keeps trying to reopen a camera that stopped working.
CAMERA_RETRY_S = 10.0

# ---------------- Listening (push-to-talk) ----------------
# Hold Space in the Theia window to talk. Whisper "small" understands Hindi
# and English well and runs on the GPU in well under a second. Without a
# usable GPU, the smaller "base" model runs on the CPU instead.
WHISPER_MODEL = "small"
WHISPER_CPU_MODEL = "base"
# Shorter presses are treated as an accidental tap; longer speech is cut off.
MIN_SPEECH_S = 0.3
MAX_SPEECH_S = 20.0

# ---------------- Conversation (the brain) ----------------
# Which brain answers questions:
#   "local"  - Gemma 3 on this laptop through Ollama. Free, private, offline.
#   "claude" - Claude online. Smarter, but paid: needs ANTHROPIC_API_KEY.
#   "off"    - only the offline keyword answers (what's around, who's here, time).
# Whatever is chosen, Theia falls back to the offline answers if it fails.
BRAIN = "local"

# Local brain (Ollama). Gemma 3 4B can see the photo and speaks Hindi.
OLLAMA_HOST = "http://127.0.0.1:11434"
LOCAL_MODEL = "gemma3:4b"
LOCAL_SEND_IMAGE = True       # False = answer from the detector's list only (faster)
LOCAL_KEEP_ALIVE = "30m"      # keep the model loaded between questions
# How long to wait for Ollama. Loading the model the first time after the
# laptop starts (3.4 GB from disk, split between the 4 GB graphics card and
# the processor) took about a minute here; answers then take a few seconds.
LOCAL_TIMEOUT_S = 300
# Ollama's context window in tokens. Its default (2048) would silently cut
# the style guide and examples; the whole prompt is about 3,500 tokens.
LOCAL_CONTEXT = 8192

# Claude brain.
BRAIN_MODEL = "claude-opus-5-5"
# The photo is shrunk to this width before sending: enough detail to read a
# sign or see clothes, fewer tokens and a faster upload.
BRAIN_IMAGE_WIDTH = 768
# How many earlier question-and-answer pairs Claude remembers.
BRAIN_HISTORY_TURNS = 8

# ---------------- Memory (the diary) ----------------
# Theia remembers the user from day to day: facts they share, how they like
# it to behave, and one short entry per day (mood, a summary, things to
# follow up). Plain text in a JSON file on this laptop, never photos or
# audio, never committed to git. False = remember nothing.
# Never used in web/server mode: website visitors are not the user.
REMEMBER = True
MEMORY_DIR = os.path.join(APP_DIR, "user_memory")
DIARY_PATH = os.path.join(MEMORY_DIR, "diary.json")
DIARY_DAYS_KEPT = 30            # older days are deleted
DIARY_DAYS_IN_PROMPT = 7        # days the brain is reminded of
DIARY_MAX_ITEMS = 30            # facts or preferences kept at most
DIARY_WRITE_EVERY = 8           # exchanges between diary updates
DIARY_WRITE_TIMEOUT_S = 20.0    # quitting never waits longer than this
FOLLOW_UP_DAYS = 3              # the morning follow-up looks this far back

# ---------------- Web server (the website's /live page) ----------------
# Start with: set THEIA_ACCESS_CODE=... then python -m server
# The server only listens on this computer; a Cloudflare tunnel makes it
# reachable from the website.
SERVER_PORT = 8000
