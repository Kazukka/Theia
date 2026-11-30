/* =========================================================
   Theia website – behaviour
   1. Detection boxes drawn on the room pictures
   2. The pixel-grid illustration
   3. The demo pop-up (dialog + tabs)
   4. Tab 1: simulated preview of planned behaviour
   5. Tab 2: live camera with face, emotion and object detection
   ========================================================= */

const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const sleep = (ms) => new Promise((r) => setTimeout(r, reduceMotion ? Math.min(ms, 150) : ms));

/* ---------- 1. Detection boxes ---------- */

// Box positions match the room drawing (800 × 480 coordinates).
const DETECTIONS = {
  door:   { x: 54,  y: 86,  w: 142, h: 246, label: "door 94%" },
  person: { x: 228, y: 116, w: 76,  h: 220, label: "person 96%" },
  face:   { x: 236, y: 120, w: 60,  h: 60,  label: "Meera · known", side: "right", face: true },
  chair:  { x: 322, y: 254, w: 116, h: 188, label: "chair 91%" },
  table:  { x: 494, y: 276, w: 232, h: 120, label: "table 88%", side: "below" },
  cup:    { x: 590, y: 238, w: 52,  h: 48,  label: "cup 86%" },
};

const SVG_NS = "http://www.w3.org/2000/svg";
function svgEl(name, attrs) {
  const node = document.createElementNS(SVG_NS, name);
  for (const key in attrs) node.setAttribute(key, attrs[key]);
  return node;
}

// Builds one box with its name tag. Tag text is monospace, so its width is predictable.
function makeBox(id) {
  const d = DETECTIONS[id];
  const g = svgEl("g", { class: "det" + (d.face ? " det-face" : ""), "data-id": id });
  g.appendChild(svgEl("rect", { class: "box", x: d.x, y: d.y, width: d.w, height: d.h, rx: 4 }));

  const tagW = d.label.length * 9 + 14;
  const tagH = 24;
  let tx = d.x;
  let ty = d.y - tagH - 4;
  if (d.side === "right") { tx = d.x + d.w + 6; ty = d.y; }
  if (d.side === "below") { ty = d.y + d.h + 4; }

  g.appendChild(svgEl("rect", { class: "tag", x: tx, y: ty, width: tagW, height: tagH, rx: 4 }));
  const text = svgEl("text", { class: "tag-text", x: tx + 7, y: ty + 17 });
  text.textContent = d.label;
  g.appendChild(text);
  return g;
}

// Hero picture: a few boxes, always visible.
const heroScene = document.getElementById("hero-scene");
["person", "face", "chair", "cup"].forEach((id) => heroScene.appendChild(makeBox(id)));

/* ---------- 2. Pixel grid ---------- */

// Brightness values (0 = black, 255 = white) for a tiny close-up of the cup.
const PIXELS = [
  214, 216, 218, 220, 219, 217, 215, 213,
  212,  96,  98,  97,  99,  95, 214, 212,
  210, 101, 247, 249, 248, 102, 120, 211,
  209, 100, 246, 250, 247, 103, 210, 118,
  208,  99, 245, 248, 246, 101, 119, 209,
  207,  97, 100,  98,  99,  96, 206, 205,
];
const grid = document.getElementById("pixel-grid");
PIXELS.forEach((v) => {
  const cell = document.createElement("span");
  cell.textContent = v;
  cell.style.background = `rgb(${v}, ${v - 4}, ${v - 12})`;
  cell.style.color = v < 150 ? "#FBF6EC" : "#2E2923";
  grid.appendChild(cell);
});

/* ---------- 3. Demo pop-up ---------- */

const demo = document.getElementById("demo");
const tabs = [document.getElementById("tab-preview"), document.getElementById("tab-camera")];
const panels = [document.getElementById("panel-preview"), document.getElementById("panel-camera")];

document.querySelectorAll("[data-open-demo]").forEach((btn) =>
  btn.addEventListener("click", () => {
    demo.showModal();
    selectTab(0);
  })
);
document.getElementById("demo-close").addEventListener("click", () => demo.close());

// Clicking the dark area outside the pop-up closes it.
demo.addEventListener("click", (e) => { if (e.target === demo) demo.close(); });

// Whenever the pop-up closes (X, Esc, backdrop): stop everything.
demo.addEventListener("close", () => { stopSim(); stopCamera(); });

function selectTab(index) {
  tabs.forEach((tab, i) => {
    const on = i === index;
    tab.setAttribute("aria-selected", on);
    tab.tabIndex = on ? 0 : -1;
    panels[i].hidden = !on;
  });
  if (index !== 0) stopSim();
  if (index !== 1) stopCamera();
}
tabs.forEach((tab, i) => {
  tab.addEventListener("click", () => selectTab(i));
  // Arrow keys move between tabs (standard keyboard pattern for tabs).
  tab.addEventListener("keydown", (e) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const next = (i + (e.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
    selectTab(next);
    tabs[next].focus();
  });
});

/* ---------- 4. Simulated preview ---------- */

const SCRIPT = {
  describe:
    "You're in the living room. There's a chair about two steps ahead of you, so go carefully. " +
    "Meera is standing by the door, on your left. The table is to your right, and your cup is on it.",
  question: "Where is my cup?",
  answer: "Your cup is on the table, a little to your right, at about waist height.",
};

const simScene = document.getElementById("sim-scene");
const simBoxes = document.getElementById("sim-boxes");
const simSteps = document.querySelectorAll("#sim-steps li");
const simStatus = document.getElementById("sim-status");
const simYou = document.getElementById("sim-you");
const simSay = document.getElementById("sim-say");
const simLive = document.getElementById("sim-live");
const playBtn = document.getElementById("sim-play");
const askBtn = document.getElementById("sim-ask");
const soundBtn = document.getElementById("sim-sound");

let simRun = 0;          // increases every time a run starts or stops; old runs notice and quit
let soundOn = true;

Object.keys(DETECTIONS).forEach((id) => simBoxes.appendChild(makeBox(id)));
const boxEl = (id) => simBoxes.querySelector(`[data-id="${id}"]`);

function setStep(name) {
  let reached = false;
  simSteps.forEach((li) => {
    const isCurrent = li.dataset.step === name;
    if (isCurrent) reached = true;
    li.classList.toggle("active", isCurrent);
    li.classList.toggle("done", !reached && name !== null);
  });
}

function resetSim() {
  setStep(null);
  simSteps.forEach((li) => li.classList.remove("done", "active"));
  simBoxes.querySelectorAll(".det").forEach((g) => g.classList.remove("on", "pulse"));
  simScene.classList.remove("scanning");
  simYou.hidden = true;
  simSay.hidden = true;
  simSay.textContent = "";
  askBtn.hidden = true;
}

function stopSim() {
  simRun++;
  if ("speechSynthesis" in window) speechSynthesis.cancel();
  playBtn.disabled = false;
}

// Shows text letter by letter; screen readers get the full sentence at once.
async function typeText(el, text, alive) {
  el.hidden = false;
  simLive.textContent = text;
  if (reduceMotion) { el.textContent = text; return; }
  el.textContent = "";
  for (let i = 0; i < text.length; i++) {
    if (!alive()) return;
    el.textContent += text[i];
    await new Promise((r) => setTimeout(r, 16));
  }
}

function pickVoice() {
  const voices = speechSynthesis.getVoices();
  return (
    voices.find((v) => v.lang === "en-IN") ||
    voices.find((v) => v.lang === "en-GB") ||
    voices.find((v) => v.lang.startsWith("en")) ||
    null
  );
}

// Reads text aloud with the browser's built-in voice. Resolves when finished.
function speak(text) {
  return new Promise((resolve) => {
    if (!soundOn || !("speechSynthesis" in window)) {
      setTimeout(resolve, 600);
      return;
    }
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    const voice = pickVoice();
    if (voice) u.voice = voice;
    u.rate = 0.95;
    let finished = false;
    const done = () => { if (!finished) { finished = true; resolve(); } };
    u.onend = done;
    u.onerror = done;
    setTimeout(done, 2000 + text.length * 90); // safety net if the browser never fires onend
    speechSynthesis.speak(u);
  });
}

async function runSim() {
  stopSim();
  const run = simRun;
  const alive = () => run === simRun && demo.open;
  resetSim();
  playBtn.disabled = true;

  setStep("look");
  simStatus.textContent = "Taking in the scene…";
  simScene.classList.add("scanning");
  await sleep(1700);
  if (!alive()) return;

  setStep("find");
  simStatus.textContent = "Finding objects…";
  for (const id of ["chair", "door", "table", "cup"]) {
    boxEl(id).classList.add("on");
    await sleep(450);
    if (!alive()) return;
  }

  setStep("recognise");
  simStatus.textContent = "Checking for familiar faces…";
  boxEl("person").classList.add("on");
  await sleep(500);
  boxEl("face").classList.add("on");
  await sleep(900);
  if (!alive()) return;

  setStep("describe");
  simStatus.textContent = "Putting it into words, obstacles first…";
  await typeText(simSay, SCRIPT.describe, alive);
  if (!alive()) return;

  setStep("speak");
  simStatus.textContent = soundOn ? "Speaking…" : "Sound is off, so the words are shown only.";
  await speak(SCRIPT.describe);
  if (!alive()) return;

  simStatus.textContent = "Now try asking Theia a question.";
  playBtn.textContent = "Replay";
  playBtn.disabled = false;
  askBtn.hidden = false;
}

async function runAsk() {
  stopSim();
  const run = simRun;
  const alive = () => run === simRun && demo.open;
  askBtn.hidden = true;
  playBtn.disabled = true;

  simYou.textContent = `“${SCRIPT.question}”`;
  simYou.hidden = false;
  simSay.hidden = true;
  setStep("describe");
  simStatus.textContent = "Listening, then looking for the cup…";
  const cup = boxEl("cup");
  cup.classList.remove("pulse");
  void cup.getBBox(); // restart the pulse animation
  cup.classList.add("pulse");
  await sleep(1200);
  if (!alive()) return;

  await typeText(simSay, SCRIPT.answer, alive);
  if (!alive()) return;
  setStep("speak");
  await speak(SCRIPT.answer);
  if (!alive()) return;

  simStatus.textContent = "That's the idea. Press Replay to watch again.";
  playBtn.disabled = false;
}

playBtn.addEventListener("click", runSim);
askBtn.addEventListener("click", runAsk);
soundBtn.addEventListener("click", () => {
  soundOn = !soundOn;
  soundBtn.setAttribute("aria-pressed", soundOn);
  soundBtn.textContent = soundOn ? "Sound: on" : "Sound: off";
  if (!soundOn && "speechSynthesis" in window) speechSynthesis.cancel();
});

/* ---------- 5. Live camera with face, emotion and object detection ---------- */

const stage = document.getElementById("cam-stage");
const video = document.getElementById("cam-video");
const boxCanvas = document.getElementById("cam-boxes");
const ctx = boxCanvas.getContext("2d");
const camBar = document.getElementById("cam-bar");
const placeholder = document.getElementById("cam-placeholder");
const fpsLabel = document.getElementById("cam-fps");
const emotionLabel = document.getElementById("cam-emotion");
const objectsLabel = document.getElementById("cam-objects");
const camMsg = document.getElementById("cam-message");
const startBtn = document.getElementById("cam-start");
const snapBtn = document.getElementById("cam-snap");
const stopBtn = document.getElementById("cam-stop");

const FACE_COLOUR = "#5FA36E";   // sage, brightened so it reads on video
const OBJECT_COLOUR = "#E07A4B"; // terracotta, brightened so it reads on video

let stream = null;
let session = 0;          // bumped on every start/stop so old loops quit
let visionPromise = null; // models load once, then stay cached

// Only touch the DOM when the text actually changes.
function setLabel(el, text, muted = false) {
  if (el.textContent !== text) el.textContent = text;
  el.classList.toggle("is-muted", muted);
}

function loadVision() {
  if (!visionPromise) {
    visionPromise = import("./vision.js").then(async (m) => ({ ...m, analyse: await m.createVision() }));
    visionPromise.catch(() => { visionPromise = null; }); // allow a retry next time
  }
  return visionPromise;
}

async function startCamera() {
  camMsg.textContent = "";
  if (!navigator.mediaDevices?.getUserMedia) {
    camMsg.textContent =
      "This browser can't open the camera here. Open the page through http://localhost, not by double-clicking the file.";
    return;
  }
  startBtn.disabled = true;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      video: { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: "user" },
      audio: false,
    });
  } catch (err) {
    startBtn.disabled = false;
    const messages = {
      NotAllowedError: "Camera permission was blocked. Allow it from the camera icon in the address bar, then try again.",
      NotFoundError: "No camera was found on this device.",
      NotReadableError: "The camera is busy. Close other apps using it (including Theia's main.py) and try again.",
    };
    camMsg.textContent = messages[err.name] || `Couldn't open the camera (${err.name}).`;
    return;
  }

  const run = ++session;
  video.srcObject = stream;
  await video.play();
  // Match the stage to the camera's real shape so nothing is cropped.
  stage.style.aspectRatio = `${video.videoWidth} / ${video.videoHeight}`;

  placeholder.hidden = true;
  camBar.hidden = false;
  snapBtn.disabled = false;
  stopBtn.disabled = false;
  setLabel(emotionLabel, "Loading models…", true);
  setLabel(objectsLabel, "the first time takes a few seconds", true);
  countFrames(run);

  let vision;
  try {
    vision = await loadVision();
  } catch (err) {
    console.error(err);
    if (run !== session) return;
    setLabel(emotionLabel, "Unavailable", true);
    setLabel(objectsLabel, "–", true);
    camMsg.textContent = "Couldn't load the detection models. Check your internet connection and turn the camera on again.";
    return;
  }
  if (run === session) detectLoop(run, vision);
}

// Camera frame rate, smoothed like main.py: 90% old value + 10% new value.
function countFrames(run) {
  let prev = performance.now();
  let lastShown = 0;
  let fps = 0;
  const schedule = () =>
    "requestVideoFrameCallback" in video ? video.requestVideoFrameCallback(tick) : requestAnimationFrame(tick);
  const tick = () => {
    if (run !== session) return;
    const now = performance.now();
    const dt = (now - prev) / 1000;
    prev = now;
    if (dt > 0) fps = fps === 0 ? 1 / dt : 0.9 * fps + 0.1 / dt;
    if (now - lastShown > 300) { fpsLabel.textContent = `${fps.toFixed(0)} fps`; lastShown = now; }
    schedule();
  };
  schedule();
}

async function detectLoop(run, vision) {
  const emotions = new vision.EmotionSmoother();
  const memory = new vision.ObjectMemory();

  while (run === session) {
    if (video.readyState >= 2) {
      let result;
      try {
        result = await vision.analyse(video);
      } catch (err) {
        console.error(err);
        result = { faces: [], objects: [] };
      }
      if (run !== session) break;

      const { faces, objects } = result;
      // The biggest face is usually the person you're facing.
      const main = faces.slice().sort((a, b) => b.w * b.h - a.w * a.h)[0];
      emotions.push(main?.expressions);
      memory.push(objects, performance.now());

      drawBoxes(faces, objects, vision.topEmotion);

      const emotion = emotions.current();
      if (emotion) setLabel(emotionLabel, `${emotion.name} ${Math.round(emotion.score * 100)}%`);
      else setLabel(emotionLabel, "No face", true);

      const names = memory.labels();
      if (names.length) setLabel(objectsLabel, names.join(", "));
      else setLabel(objectsLabel, "Nothing recognised", true);
    }
    await new Promise(requestAnimationFrame);
  }
}

/* The video is shown with object-fit: cover and mirrored, so camera
   pixel coordinates are mapped onto the canvas the same way. */
function drawBoxes(faces, objects, topEmotion) {
  const dpr = window.devicePixelRatio || 1;
  const cw = stage.clientWidth;
  const ch = stage.clientHeight;
  const pw = Math.round(cw * dpr);
  const ph = Math.round(ch * dpr);
  if (boxCanvas.width !== pw || boxCanvas.height !== ph) {
    boxCanvas.width = pw;
    boxCanvas.height = ph;
  }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, cw, ch);

  const vw = video.videoWidth;
  const vh = video.videoHeight;
  const scale = Math.max(cw / vw, ch / vh);
  const offX = (cw - vw * scale) / 2;
  const offY = (ch - vh * scale) / 2;
  const map = (b) => {
    const w = b.w * scale;
    return { x: cw - (offX + b.x * scale) - w, y: offY + b.y * scale, w, h: b.h * scale };
  };

  for (const o of objects) {
    drawBox(map(o), `${o.label} ${Math.round(o.score * 100)}%`, OBJECT_COLOUR, cw, ch);
  }
  for (const f of faces) {
    drawBox(map(f), `Face · ${topEmotion(f.expressions).name}`, FACE_COLOUR, cw, ch);
  }
}

function drawBox(r, text, colour, cw, ch) {
  ctx.lineWidth = 2.5;
  ctx.strokeStyle = colour;
  ctx.beginPath();
  ctx.roundRect(r.x, r.y, r.w, r.h, 6);
  ctx.stroke();

  ctx.font = '600 13px "Lucida Sans Unicode", "Lucida Grande", system-ui, sans-serif';
  const tagW = ctx.measureText(text).width + 14;
  const tagH = 22;
  // The tag sits above the box; if there's no room, it tucks inside the top edge.
  const tx = Math.min(Math.max(r.x - 1, 0), cw - tagW);
  const ty = r.y - tagH - 3 >= 0 ? r.y - tagH - 3 : Math.min(r.y + 3, ch - tagH);
  ctx.fillStyle = colour;
  ctx.beginPath();
  ctx.roundRect(tx, ty, tagW, tagH, 5);
  ctx.fill();
  ctx.fillStyle = "#fff";
  ctx.textBaseline = "middle";
  ctx.fillText(text, tx + 7, ty + tagH / 2 + 1);
}

function stopCamera() {
  session++;
  if (stream) stream.getTracks().forEach((t) => t.stop());
  stream = null;
  video.srcObject = null;
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, boxCanvas.width, boxCanvas.height);
  stage.style.aspectRatio = "";
  camBar.hidden = true;
  placeholder.hidden = false;
  fpsLabel.textContent = "-- fps";
  startBtn.disabled = false;
  snapBtn.disabled = true;
  stopBtn.disabled = true;
}

// Like pressing S in main.py: saves a clean frame (no boxes) as a timestamped JPG.
function saveSnapshot() {
  if (!stream) return;
  const canvas = document.createElement("canvas");
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  canvas.getContext("2d").drawImage(video, 0, 0);
  const stamp = new Date().toISOString().replace(/[-:]/g, "").replace("T", "_").slice(0, 15);
  canvas.toBlob((blob) => {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `theia_${stamp}.jpg`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    camMsg.textContent = `Saved ${link.download} to your downloads.`;
  }, "image/jpeg", 0.92);
}

startBtn.addEventListener("click", startCamera);
stopBtn.addEventListener("click", stopCamera);
snapBtn.addEventListener("click", saveSnapshot);
