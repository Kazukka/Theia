# Decision Log – Theia

| Decision | Reason | Alternatives considered |
|----------|--------|-------------------------|
| Use Python 3.11 instead of 3.14 | AI libraries planned for later phases (PyTorch, YOLO/Ultralytics, Whisper) publish tested wheels for 3.11; very new versions like 3.14 often lack prebuilt packages. | Python 3.14 (newest, but poor AI library support); Python 3.10/3.12 |
| Use a virtual environment (`venv`) | Keeps project packages isolated from the system Python, makes setup reproducible via `requirements.txt`, and avoids version clashes with other projects. | Installing globally; Conda environments |
| Use the DirectShow backend (`cv2.CAP_DSHOW`) on Windows, with fallback to default | DirectShow usually opens webcams faster on Windows and applies resolution settings reliably. The fallback keeps the app working if DirectShow fails. | Default backend only (MSMF on Windows: slower startup on some laptops); MSMF explicitly |
| Separate `camera` module with a `Camera` class | Keeps camera logic apart from display code, so the same class can feed frames to YOLO in Phase 2 without changes. Also easier to test and explain. | Putting all camera code directly in `main.py` |
| Keep all settings in `config.py` | One place to change camera index, resolution, window name and folders; no "magic numbers" scattered across files. | Hard-coded values in each file; JSON/YAML config file; command-line arguments |

## Stage A – Object detection

| Decision | Reason | Alternatives considered |
|----------|--------|-------------------------|
| YOLO26 nano (`yolo26n.pt`) | The newest Ultralytics model, and the nano size runs in real time on a 4 GB RTX 2050 (and still works on CPU). The 80 COCO classes cover the everyday objects Theia needs. | Larger YOLO26 models (more accurate, but slower and use more VRAM); older YOLO11n / YOLOv8n; cloud vision APIs (need the internet) |
| Ultralytics built-in tracking with ByteTrack (`persist=True`) | Gives each object a stable ID across frames, so later stages can announce an object once instead of on every frame. ByteTrack uses only box positions, so it is fast and needs no appearance model. | No tracking (repeats every frame); BoT-SORT (adds appearance matching we don't need); writing our own tracker |
| Filter to a short list of useful classes inside YOLO (`classes=`) | Fewer, more relevant announcements, and the model skips the rest itself. "door" was requested but is not a COCO class, so it is left out rather than faked. | Report all 80 classes; filter after detection |
| Nearness from box height ("close" / "a bit farther"), never metres | A single webcam can't measure distance. Box height is a rough hint that works for most objects, so we only use vague words and never promise an exact distance. | Depth-estimation model (heavy on 4 GB VRAM); stereo camera / depth sensor (extra hardware) |
| Approaching = box area grew by 1.3x within ~1 s | Simple to explain and test. Requiring half a second of history stops one noisy frame from triggering it. | Comparing only two frames (too noisy); speed estimation from depth |
| Position from frame thirds (left / ahead / right) | Matches how a person would give directions, and is easy to check by eye. | Clock directions ("2 o'clock"); angles in degrees |
| `WorldState` with a lock and immutable snapshots | Detection, alerts and conversation will run on different threads. A lock keeps updates consistent, and frozen snapshots mean readers never see a half-updated scene. | Global variables (race conditions); a queue of detections (harder to ask "what is there now?") |
| Detect every Nth frame (`DETECT_EVERY_N_FRAMES`) | Keeps the video window smooth if detection is slower than the camera; boxes from the last run are drawn in between. | Detecting every frame (can stutter on CPU); a separate detection thread (more complex than needed for now) |
| PyTorch CUDA build from the PyTorch index | The default PyPI `torch` wheel for Windows is CPU-only. The CUDA build lets YOLO use the RTX 2050. If CUDA is unavailable, the code falls back to the CPU and says why. | CPU-only PyTorch (slower); ONNX Runtime / TensorRT export (faster but more setup) |
| Ultralytics usage analytics turned off (`sync: False`) | Theia should not send data to the internet unless the user chooses an online feature. | Leaving the default on |
| No face recognition | Privacy: Theia must never identify people. It only says that a person is there. | Face recognition (dropped from the plan) |

## Repository layout

| Decision | Reason | Alternatives considered |
|----------|--------|-------------------------|
| Python app in `device/`, Lovable website at the repo root | Lovable syncs the repo root, so the website has to stay there. Keeping the device app in its own folder lets both live in one repo without touching each other's files. | Separate repos (two places to look); website in a subfolder (breaks the Lovable sync) |
| File paths in `config.py` built from the folder of `config.py` | The model and snapshot folder are found the same way whether the app is started from `device/` or from the repo root. | Paths relative to the current directory (a run from the root would download a second copy of the model there) |

## Stage A upgrade – depth, smoothing and top-down view

| Decision | Reason | Alternatives considered |
|----------|--------|-------------------------|
| YOLO26s instead of YOLO26n | Finds more and smaller objects. Together with depth it still runs at about 40 ms on the RTX 2050 when both run on the same frame. Nano is one line away in `config.py` for slower machines. | YOLO26m (more accurate, too slow next to depth on 4 GB VRAM); staying on nano |
| Depth Anything V2 Small for relative depth | Small (25M parameters, 84 MB VRAM in half precision), runs in ~20 ms at 252 px input, and works offline after one download. Gives "nearer / farther", which is all Theia claims. | MiDaS small (older, less accurate); metric-depth models (would tempt us to say metres, which a single webcam can't do reliably); stereo camera (extra hardware) |
| Own resize and normalisation before the depth model | The Hugging Face processor resized on the CPU at 518 px and took ~57 ms. Resizing with OpenCV to 252 px brought it to ~20 ms. | Using the processor as is |
| Depth every 2nd frame | Depth changes slowly; the last map is reused in between. | Every frame (slower); a separate thread (more complex) |
| Depth scaled 0..1 per frame (2nd–98th percentile) | The model's output has no fixed scale, so each frame is scaled by itself. Downside: the nearest thing always looks near, so depth alone may only call something "close" if its box is at least 20% of the frame height. | Fixed scale (breaks when the scene changes) |
| Moving-average smoothing per track ID | Stops boxes and the top-down dots jittering. The approach check still uses the raw boxes, so warnings are not delayed. | Kalman filter (better, harder to explain); no smoothing |
| Top-down panel, stretched fan, "not to scale" label | Shows at a glance where things are around the user, like a car display. It is labelled as relative so nobody reads it as a map in metres. | Distances on the panel (against the no-exact-distance rule); no panel |

## Stage B – Alerts and voice

| Decision | Reason | Alternatives considered |
|----------|--------|-------------------------|
| Kokoro-82M (`kokoro-onnx`, int8 model, voice `bm_george`) on the CPU | The most natural-sounding small offline voice we tried. The int8 model is 88 MB and keeps the GPU free for YOLO and depth. | Kokoro on the GPU (faster, but competes for 4 GB VRAM); cloud voices (need the internet) |
| One engine interface, Kokoro then Piper then pyttsx3 | Theia must never go silent because one model file is missing. Each engine only turns text into samples, so web mode can reuse them to send audio to a browser. | A single engine; playing audio inside each engine |
| A fresh pyttsx3 engine for every sentence | On Windows a reused pyttsx3 engine hangs forever on the second `runAndWait()`. Found while timing the engines. | Calling Windows SAPI directly through comtypes |
| Warnings have one fixed wording each and are generated in advance | A warning must start at once (cached: ~0.1 ms) and be instantly recognisable. Kokoro needs ~0.75 s for a new sentence, which is too slow for a hazard. 87 phrases take ~105 s once, then load in ~0.5 s. | Generating warnings live (0.75 s delay); varied warning wording |
| Speech on two threads (generate, play) with "generations" | The camera loop never waits for audio. A warning bumps the generation number, so older queued or playing speech is stopped and dropped, with no locks around playback. | One thread (a warning would wait for the current sentence to be generated) |
| Long text split into sentences | The first sentence plays while the next is generated, so time to first audio is one sentence, not the whole message. | Generating the whole message first |
| Hazard = approaching, or close and ahead | These are the cases where the user may walk into something. Something close but to the side is described, not alarmed. | Every close object (too many alarms) |
| Each tracked object announced once, after 0.6 s, with cooldowns | Avoids a stream of repeats and one-frame false detections. The same kind of object waits 20 s, any two announcements are 2.5 s apart, a hazard for the same object repeats after 6 s. | Announcing every frame; one global cooldown only |
| Saying out loud when the camera fails, it's too dark or the lens is covered | Silence must never be mistaken for "nothing there". Problems must last 1.5 s before being announced, so a shadow doesn't trigger it. The camera is retried for 10 s before Theia gives up. | Printing to the console only (useless to a blind user) |
| Wording rules tested automatically | The test generates every greeting, warning and hundreds of random descriptions and checks for numbers, distance units, safety promises and raw labels. | Reviewing the wording by eye |
