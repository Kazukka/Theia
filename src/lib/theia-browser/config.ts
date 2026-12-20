/**
 * Settings for the in-browser demo (/demo). The values match device/config.py,
 * so Theia behaves the same in the browser as on the laptop.
 */

// ---- Detection ----
export const CONFIDENCE_THRESHOLD = 0.45;
export const NMS_IOU = 0.6;
export const MAX_DETECTIONS = 40;
// Longest side of the image the detector sees. WebGPU is fast enough for the
// full size; plain WebAssembly (most phones) gets a smaller image.
export const DETECT_SIZE_GPU = 640;
export const DETECT_SIZE_CPU = 480;

// ---- Depth (Depth Anything V2 Small: relative, never metres) ----
export const DEPTH_HEIGHT_GPU = 252; // multiple of 14
export const DEPTH_HEIGHT_CPU = 182;
export const DEPTH_EVERY_GPU = 2; // frames
export const DEPTH_EVERY_CPU = 4;

// ---- Scene description (device/config.py) ----
export const CAMERA_FOV_DEG = 70; // for the top view
export const CLOSE_HEIGHT_RATIO = 0.5;
export const DEPTH_CLOSE = 0.7;
export const DEPTH_MIN_HEIGHT_RATIO = 0.2;
export const SMOOTHING = 0.5;
export const APPROACH_WINDOW_S = 1.0;
export const APPROACH_GROWTH = 1.3;
export const TRACK_FORGET_S = 3.0;
export const TRACK_MATCH_IOU = 0.3;

// ---- Announcements ----
// Quiet by default, like the laptop (device/config.py): only hazards are
// spoken unasked. The demo has a switch to describe new things as well.
export const ANNOUNCE_NEW_OBJECTS = false;
export const ANNOUNCE_GAP_S = 2.5;
export const SAME_KIND_COOLDOWN_S = 20.0;
export const HAZARD_COOLDOWN_S = 6.0;
export const CLOSE_REPEAT_S = 30.0;
export const CONFIRM_S = 0.6;
// An ordinary sentence still waiting this long is about an old scene: drop it.
export const STALE_SPEECH_S = 6.0;

// ---- View check ----
export const DARK_LEVEL = 35;
export const BLOCKED_SPREAD = 12;
export const VIEW_PROBLEM_S = 1.5;

// ---- Frames ----
export const MIN_FRAME_GAP_MS = 100; // at most 10 frames a second

// ---- Listening ----
export const MIC_RATE = 16000;
export const MIN_SPEECH_S = 0.3;
export const MAX_SPEECH_S = 20.0;

// ---- Models ----
export const DETECTOR_URL = "/models/theia-yoloe.onnx";
export const LABELS_URL = "/models/theia-labels.json";
const DEPTH_REPO =
  "https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/main/onnx";
export const DEPTH_URL_GPU = `${DEPTH_REPO}/model_fp16.onnx`;
export const DEPTH_URL_CPU = `${DEPTH_REPO}/model_quantized.onnx`;
// Theia's two voices, as in device/config.py: Piper (fast, the default in
// the browser) and Kokoro (most natural, but slow in a browser).
export type VoiceEngine = "piper" | "kokoro";
const PIPER_VOICE =
  "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/hfc_female/medium";
export const PIPER_MODEL_URL = `${PIPER_VOICE}/en_US-hfc_female-medium.onnx`;
export const PIPER_CONFIG_URL = `${PIPER_VOICE}/en_US-hfc_female-medium.onnx.json`;
export const VOICE_MODEL = "onnx-community/Kokoro-82M-v1.0-ONNX";
export const VOICE_NAME = "af_heart"; // the desktop app's English voice
export const EARS_MODEL_GPU = "onnx-community/whisper-base.en";
export const EARS_MODEL_CPU = "onnx-community/whisper-tiny.en";
// The conversation brain: Gemma 3 (1B), the small sibling of the laptop's
// Gemma 3 (4B). About 1 GB, downloaded once; WebGPU with 16-bit maths only.
// Pinned to the April 2025 export: later ones use operators that this
// onnxruntime-web build (1.22, inside transformers.js 3.8.1) can't run.
export const BRAIN_MODEL = "onnx-community/gemma-3-1b-it-ONNX-GQA";
export const BRAIN_REVISION = "e05326d9bfe91af70fcef3a82154a8047d851926";
export const BRAIN_MAX_TOKENS = 120; // short spoken answers
export const CLIPS_URL = "/voice/"; // + "piper/" or "kokoro/"

// onnxruntime-web's WebAssembly files, from the CDN copy transformers.js
// itself uses (same onnxruntime-web build), so the browser downloads them once.
export const ORT_WASM_PATH = "https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.8.1/dist/";
