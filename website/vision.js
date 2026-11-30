/* =========================================================
   Theia website – in-browser vision
   Loaded only when the live camera is turned on.

   Faces + emotion : face-api (TinyFaceDetector + FaceExpressionNet)
   Objects         : MediaPipe ObjectDetector (EfficientDet-Lite0, 80 COCO classes)

   Everything runs on this device. The libraries and model files are
   downloaded once from a CDN; camera frames never leave the browser.
   ========================================================= */

const FACE_API = "https://cdn.jsdelivr.net/npm/@vladmandic/face-api@1.7.15/dist/face-api.esm.js";
const FACE_MODELS = "https://cdn.jsdelivr.net/npm/@vladmandic/face-api@1.7.15/model/";
const MEDIAPIPE = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.2.3/vision_bundle.mjs";
const MEDIAPIPE_WASM = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.2.3/wasm";
const OBJECT_MODEL =
  "https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite0/float16/1/efficientdet_lite0.tflite";

const EMOTION_NAMES = {
  neutral: "Neutral",
  happy: "Happy",
  sad: "Sad",
  angry: "Angry",
  fearful: "Afraid",
  disgusted: "Disgusted",
  surprised: "Surprised",
};

async function loadFaces() {
  const faceapi = await import(FACE_API);
  await faceapi.tf.setBackend("webgl").catch(() => faceapi.tf.setBackend("cpu"));
  await faceapi.tf.ready();
  await Promise.all([
    faceapi.nets.tinyFaceDetector.loadFromUri(FACE_MODELS),
    faceapi.nets.faceExpressionNet.loadFromUri(FACE_MODELS),
  ]);
  const options = new faceapi.TinyFaceDetectorOptions({ inputSize: 320, scoreThreshold: 0.5 });

  return async (video) => {
    const results = await faceapi.detectAllFaces(video, options).withFaceExpressions();
    return results.map((r) => {
      const { x, y, width, height } = r.detection.box;
      return { x, y, w: width, h: height, expressions: r.expressions };
    });
  };
}

async function loadObjects() {
  const { FilesetResolver, ObjectDetector } = await import(MEDIAPIPE);
  const fileset = await FilesetResolver.forVisionTasks(MEDIAPIPE_WASM);
  const make = (delegate) =>
    ObjectDetector.createFromOptions(fileset, {
      baseOptions: { modelAssetPath: OBJECT_MODEL, delegate },
      runningMode: "VIDEO",
      scoreThreshold: 0.45,
      maxResults: 8,
    });
  // GPU is much faster, but not every laptop driver supports it.
  const detector = await make("GPU").catch(() => make("CPU"));

  let lastTime = 0;
  return (video) => {
    // MediaPipe needs a strictly increasing timestamp.
    const now = Math.max(performance.now(), lastTime + 1);
    lastTime = now;
    return detector.detectForVideo(video, now).detections.map((d) => ({
      x: d.boundingBox.originX,
      y: d.boundingBox.originY,
      w: d.boundingBox.width,
      h: d.boundingBox.height,
      label: d.categories[0].categoryName,
      score: d.categories[0].score,
    }));
  };
}

// Loads both models in parallel. Returns one function that analyses a video frame.
export async function createVision() {
  const [detectFaces, detectObjects] = await Promise.all([loadFaces(), loadObjects()]);
  return async (video) => {
    const objects = detectObjects(video);
    const faces = await detectFaces(video);
    return { faces, objects };
  };
}

/* ---------- Smoothing, so labels don't flicker frame to frame ---------- */

// Averages each face expression score over the last few frames.
export class EmotionSmoother {
  constructor(frames = 8) { this.frames = frames; this.history = []; }

  push(expressions) {
    if (expressions) this.history.push(expressions);
    else this.history.shift(); // no face: let the old reading fade out
    if (this.history.length > this.frames) this.history.shift();
  }

  current() {
    if (this.history.length === 0) return null;
    const totals = {};
    for (const e of this.history) for (const k in EMOTION_NAMES) totals[k] = (totals[k] || 0) + e[k];
    const [key, sum] = Object.entries(totals).sort((a, b) => b[1] - a[1])[0];
    return { name: EMOTION_NAMES[key], score: sum / this.history.length };
  }
}

// Keeps an object listed until it has been missing for `holdMs`.
export class ObjectMemory {
  constructor(holdMs = 900) { this.holdMs = holdMs; this.seen = new Map(); }

  push(objects, now) {
    for (const o of objects) {
      const prev = this.seen.get(o.label);
      if (!prev || prev.time !== now) this.seen.set(o.label, { time: now, count: 1 });
      else prev.count++;
    }
    for (const [label, v] of this.seen) if (now - v.time > this.holdMs) this.seen.delete(label);
  }

  labels() {
    return [...this.seen.entries()]
      .sort((a, b) => b[1].time - a[1].time || a[0].localeCompare(b[0]))
      .map(([label, v]) => (v.count > 1 ? `${label} ×${v.count}` : label));
  }
}

export function topEmotion(expressions) {
  let best = "neutral";
  for (const k in EMOTION_NAMES) if (expressions[k] > expressions[best]) best = k;
  return { name: EMOTION_NAMES[best], score: expressions[best] };
}
