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

## Stage B+ – Better detection, clothing, female voice

| Decision | Reason | Alternatives considered |
|----------|--------|-------------------------|
| YOLOE-26s with our own list of ~160 things | COCO's 80 classes miss what matters to a blind user (doors, stairs, poles, kerbs, glass doors). YOLOE finds whatever names we give it, at ~25 ms per frame. | YOLOE prompt-free (4,585 tags, but it invented things like "squeeze" and "charm" on test photos); YOLO26s (no doors or stairs) |
| Vocabulary built into a saved model by a setup script | Turning names into search terms needs a 254 MB text encoder and took 234 s the first time (mostly the download). Saving the result once means the app loads the detector in 0.1 s and runs offline. The detector warns if the list changes without a rebuild. | Building the vocabulary at every start (13 s even with the encoder downloaded) |
| "Coming towards you" only for things that move by themselves; "close in front" only for obstacles | A chair can't approach; the user walks towards it, which the close-ahead warning covers. A cup close ahead is not a danger. This also keeps the pre-made warnings to 96. | Warning for every approaching or close object (many false alarms, ~640 phrases to generate) |
| Walls, windows and similar are warned about but never described | "I can see a wall" every time the camera turns is noise. | Describing everything |
| Clothing colour from pixel colours in the chest and leg areas | Fast (no extra model), offline, and easy to explain. If no colour covers 35% of the area, Theia says nothing rather than guess. Legs are only described when the whole body is in view. | A vision-language model (slower; comes with the online brain in Stage D) |
| Describe people by clothing, never by gender, age or identity | Agreed with the user: guesses are often wrong and the project promises never to identify people. A test fails if a sentence contains man, woman, boy, girl, male or female. | Guessing gender when asked |
| Female voices: Kokoro `af_heart` (English) and `hf_alpha` (Hindi); Piper `hfc_female` and `priyamvada`; Windows Zira | The user found the male voice unnatural. `af_heart` is Kokoro's best-rated voice. Every fallback is female too, so the voice doesn't suddenly change character. | `bf_emma` (British, slightly flatter) |
| Voice and cache keyed by language | Stage D replies in the user's language. Warning audio files are named after the exact voice, so changing voice regenerates them instead of mixing voices. | One voice for every language |
| One `setup_models.py` instead of separate download scripts | One command prepares everything a fresh laptop needs. | Several scripts to remember |

## Stage C – Push-to-talk

| Decision | Reason | Alternatives considered |
|----------|--------|-------------------------|
| Hold Space to talk (push-to-talk) | The microphone is only open while the user wants it to be, so Theia never answers background chatter or its own voice, and nothing is recorded otherwise. | Always listening with a wake word (privacy, false triggers, harder) |
| pynput for the key, only while Theia's window is in front | OpenCV only reports key presses, not releases, so it can't tell how long a key is held. pynput hears every window, so we check the window title first and ignore Space typed elsewhere. | A toggle (press to start, press to stop: easy to forget it's on) |
| faster-whisper "small" on the GPU, "base" on the CPU as fallback | "small" understands Hindi and English well. On the CPU it took 3.3 s for a 2-second sentence, too slow for a conversation, so the CPU fallback uses the smaller model. | "medium" (more accurate, too big next to YOLOE and depth on 4 GB); cloud speech-to-text |
| CUDA 12 libraries from pip, loaded by path | PyTorch here uses CUDA 13, but faster-whisper (CTranslate2) needs CUDA 12's cuBLAS and cuDNN; the first GPU attempt failed with "cublas64_12.dll not found". NVIDIA's pip packages provide them; we add their folders to the DLL search path. | Installing the CUDA 12 toolkit system-wide |
| Theia stops talking and chimes when you start, chimes again when you stop | The user knows exactly when Theia is listening without seeing the screen. Hazard warnings still interrupt, even while listening. | A spoken "I'm listening" (slower) |
| Transcription on a background thread | Whisper takes a moment; the camera, detection and warnings keep running meanwhile. | Transcribing in the camera loop (freezes the video and the warnings) |
| Whisper detects the language | The user can speak English or Hindi without switching anything. Stage D answers in that language. | A fixed language setting |
| Offline keyword answers (what's around, who's here, the time) | Useful straight away and with no internet; they stay as the fallback when the online brain is unreachable. Matched in English and Hindi. | Waiting for Stage D for any answer |
| The time in words, rounded to five minutes | "About twenty past nine in the evening" is how a friend says it, and keeps the no-digits rule simple. | Reading out "21:18" |
| Audio kept in memory only | Recordings are never saved to disk. | Saving recordings for debugging |

## Stage D – Conversation

| Decision | Reason | Alternatives considered |
|----------|--------|-------------------------|
| Claude (`claude-opus-5-5`) as the online brain, with the camera photo | Agreed with the user: Theia will run as a public website demo, so it needs a strong, friendly, multilingual brain that can look at the scene. A model small enough for a 4 GB GPU would be noticeably weaker, especially in Hindi. | A local vision-language model (offline, but weaker and competes for VRAM with YOLOE, depth and Whisper) |
| Hazard warnings never go through the brain | Warnings must be instant and predictable; an online model can be slow, unreachable or wrong. The brain is only for conversation. | Letting the model decide what is dangerous |
| Photo + the detector's list + the time sent with each question | The photo lets Claude see details the detector doesn't know (signs, clothes, what someone is doing); the detector list adds positions and nearness in Theia's own words. | Photo only; detector list only |
| Photo shrunk to 768 px wide, JPEG | Enough detail to read a sign or see clothes, with fewer tokens and a faster upload. | Full 1280 px (slower, costs more, little gain) |
| Low effort, answers streamed sentence by sentence | Chat needs quick, short replies. Speaking each sentence as soon as it arrives means Theia starts talking before the whole answer is written. | Waiting for the full answer (slower to first word) |
| Persona and rules in the system prompt, cached | One stable prompt (friend-like, short spoken replies, no distances, no safety promises, describe people by clothing never by gender or identity, English or Hindi) is the same for every question, so it is cached and cheaper. | Rules repeated in every message |
| Conversation memory kept as text only, last eight exchanges | Theia remembers what was said ("what about the other one?"), but old photos cost a lot and say little about the present, so only the current photo is sent. | Keeping every photo (expensive); no memory |
| Server-side refusal fallback (`fallbacks: "default"`) | If the model declines a question, the API retries it on another model in the same call instead of leaving the user with silence. If everything declines, Theia says politely that it can't help with that. | No fallback |
| Answers in English or Hindi only | Those are the languages Theia has voices for. For any other language Claude answers in English and says so, rather than producing text the voice would read badly. | Answering in any language (unreadable for the voice) |
| Offline fallback | Without a key or internet Theia says it can't reach its online brain and answers what it can locally (what's around, who's here, the time). Hazard warnings never depend on the internet. | Going silent |
| A new question cancels the old answer | When the user starts talking, the remaining sentences of the previous answer are dropped. | Finishing the old answer first |
| The API key lives in an environment variable | It is never written into the code or committed to git. | A key in config.py |
| Photos and speech sent only when the user asks something, never saved | Privacy: nothing leaves the laptop unless the user presses the talk key. | Sending frames continuously |

### Stage D update – a free brain by default

| Decision | Reason | Alternatives considered |
|----------|--------|-------------------------|
| Default brain: Gemma 3 4B on the laptop through Ollama | The user wants Theia free. A local model costs nothing, has no limits, keeps photos on the laptop and works offline. Gemma 3 can look at images and is multilingual (including Hindi), so it can use the same photo and persona as the Claude brain. The website demo also runs through the laptop's server, so visitors use it for free too. | Claude (about one US cent per question); Google Gemini's free tier (rate limits, and on the free tier Google may use the photos sent to improve its products); offline keyword answers only |
| The brain is one setting (`BRAIN = "local"`, `"claude"` or `"off"`) | Switching needs no code changes. Both brains share the persona prompt and stream answers sentence by sentence through the same interface. | Separate code paths for each brain |
| Ollama installed by the user, model downloaded by `setup_models.py` | Ollama is a normal Windows program; the model download is part of the one setup command. | Bundling the model in the repository (3.3 GB, far too big for git) |

## Web mode – the live demo on the website

| Decision | Reason | Alternatives considered |
|----------|--------|-------------------------|
| The laptop is the engine; the website only carries camera, microphone and sound | Lovable hosts the page for free, but the models need a GPU. Running them on the laptop keeps the demo free and uses the same code as the desktop app. | A cloud GPU server (costs money); running models in the browser (too heavy for phones) |
| A shared `core/pipeline.py` for both desktop and web | The per-frame work (view check, depth, detection, warnings, descriptions) is written once, so the two modes can't drift apart. | Copying the loop into the server |
| The normal Speaker with a `WebPlayer` | Queueing, hazard interruption and the warning cache work exactly as on the desktop; the player only sends WAV to the browser instead of the speakers. | A separate web voice (duplicated logic) |
| WebSocket with small binary messages (first byte says frame, mic audio or speech) | One connection carries everything both ways with little overhead. | Separate HTTP requests per frame (slower, more code) |
| Next frame only after "frame_done", 4 frames a second | Frames never queue up; if the server is busy the browser simply skips frames, so Theia always reacts to the newest view. Measured round trip: ~50 ms per frame. | Streaming frames freely (delays build up) |
| Rear camera by default, 640 px JPEG frames | Theia should see what is in front of the user; 640 px is enough for detection and quick to upload from a phone. | Full-resolution frames |
| The page plays only Theia's own audio | The browser's built-in speech would sound different and could say things Theia didn't. A "stop" message clears playback before warnings. | Browser speechSynthesis |
| Pre-recorded "Theia is offline" clip on the website | If the connection drops, the page says so out loud, so silence is never mistaken for a clear path. It also plays if the server can't be reached at all. | Silent failure; a visual message only |
| Secret access code from an environment variable, checked with `compare_digest` | Only people you give the code to can use your laptop's camera models. The server refuses to start without a code of 8+ characters, and the code is never written into the code or the page. | No code (anyone could connect); a code in the repository |
| One visitor at a time | The laptop's GPU can serve one person smoothly; a second visitor gets a clear "busy" message. | Several visitors sharing the GPU |
| Server listens on 127.0.0.1 only, reached through a Cloudflare quick tunnel | The laptop isn't opened to the network. The tunnel gives an HTTPS address, which the HTTPS website needs, without router setup. The address changes per run, so the page has an address field (and accepts `?server=`). | Port forwarding (exposes the laptop); a fixed tunnel (needs a domain) |
| Frames and audio handled in memory only, visitors' speech not logged | Privacy: nothing from a visitor is stored. | Logging for debugging |
| Hold-to-talk button works with touch, mouse and keyboard, with `aria-pressed` and a status region | Blind visitors use screen readers and keyboards; the button is large and announces its state. | A small tap-to-toggle mic button |
| ScriptProcessorNode for the microphone | Works in every browser without a separate worklet file. It is marked old, but still supported. | AudioWorklet (more code, extra file) |

## Stage D+ – Theia as a friend

| Decision | Reason | Alternatives considered |
|----------|--------|-------------------------|
| Quiet by default (`ANNOUNCE_NEW_OBJECTS = False`): only hazards are spoken unasked | A friend doesn't name every chair. Hazard warnings (`alerts/announcer.py`) are unchanged and still interrupt everything; descriptions come when asked. | Announcing every new object (tiring in a busy room); a "quiet" voice command (easy to forget it's on) |
| "Tell me when you see X" is handled by `alerts/watcher.py`, before any brain | It works offline, answers instantly, and can't be lost by a slow model. The brain can also ask for it with a hidden `[watch: X]` tag, removed before speaking. Gives up after `WATCH_TIMEOUT_S`. | Asking the brain every frame (slow, costly); only offline phrases |
| One style guide (`conversation/style_guide.py`) and ~30 example conversations (`examples.py`) shared by both brains | Gemma learns tone far better from examples than from rules. Both brains get the same text, so switching brains doesn't change Theia's character. A test checks every example obeys the safety rules and is at most three sentences. | Separate prompts per brain (they drift apart); fine-tuning a model (needs data and a GPU we don't have) |
| Fixed Ollama context window (`LOCAL_CONTEXT = 8192`) in every call | The guide plus examples are about 3,200 tokens; Ollama's default 2,048 would silently cut them off. The same size in every call stops Ollama reloading the model. | The default window; a different size per call (reloads the model) |
| Mood guessed after each answer, on its own thread, never spoken (`conversation/mood.py`) | It must never delay the spoken answer. For Ollama the question is one more message in the same conversation, so the model reuses what it has already read; `format="json"` makes the answer easy to check. Offline, whole-word keywords. | A JSON field inside every answer (slows the first spoken word, and Gemma would sometimes say it aloud); no mood at all |
| A diary in readable JSON (`memory/diary.py`, `user_memory/diary.json`) | The user can open it and see exactly what Theia remembers. Text only: no photos, no audio. The last 30 days are kept, the last 7 go into the prompt. Saved by writing a new file and swapping it in, so a crash never leaves half a file. | A database (harder to inspect and explain); remembering whole conversations (large, and more private than needed) |
| The brain writes the diary every 8 exchanges and on goodbye, in the background, with a 20 s limit on quit | Summaries are short and need judgement, which the brain is good at. Doing it rarely and in the background keeps conversation fast; the time limit means quitting never hangs. | After every message (slow); only on quit (lost if the laptop crashes) |
| Morning: the fixed greeting first, then maybe one line from the brain | The greeting is instant and the same as before. The follow-up is asked only if a recent day had a low mood or an open thread, once a day; the brain may answer "-" to say nothing. It is normal speech, so hazard warnings still interrupt it. | The brain writes the whole greeting (slow start); always following up (pushy) |
| Voice commands for memory: "what do you remember about me?", "remember that...", "forget yesterday", "forget everything" (asks once to confirm) | The user stays in control of what is kept, without touching files. "Forget everything" deletes the file. | Only a settings switch; deleting without confirming (easy to say by mistake) |
| **Privacy:** memory is on by default on the desktop, off in web mode, and stays on the laptop with the local brain | Website visitors are not the user, so `server/session.py` never loads the diary. With `BRAIN = "claude"` the diary text is sent to Anthropic with each question (stated in the README). `REMEMBER = False` turns it off; the folder is in `.gitignore`. | Memory on everywhere (visitors would read and change the user's diary); no memory (Theia can't follow up) |
| `tests/eval_conversation.py`: a two-day conversation with the real local brain | Unit tests use fakes, so they can't judge the model's answers. The eval flags rule breaks, long answers, markdown, machine phrases and repeated openings, and gives a score to compare prompt changes. | Only unit tests; judging by ear each time |
| Ollama timeout raised to `LOCAL_TIMEOUT_S = 300` | Only 13 of Gemma 3 4B's 35 layers fit on the 4 GB RTX 2050, so the first load after a restart (3.4 GB from disk) took about a minute, and the old 60-second limit cancelled it. Once loaded, answers take about two and a half seconds. | Keeping 60 s (the first question fails); a smaller model (worse answers) |
| First real-model results (21 December 2026) | Two-day eval with Gemma 3 4B: 88 to 96% of 25 answers followed every check; median 2.5 s to a full answer. Fixes it led to: the diary now writes "they" (it had written "his"), Hindi heard adds "Reply in Hindi, in Devanagari" to the message (Gemma had answered Hindi in English), and the word "safe" is ruled out even in "safe travels". Remaining: an occasional fourth sentence when the user is upset. | Trusting the unit tests alone (they use fake brains) |
