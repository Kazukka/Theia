# Theia – AI Visual Companion

Theia is a third-year engineering mini project: an AI visual companion for blind
and visually impaired people. It is planned to use a camera to understand the
surroundings and describe them to the user out loud.

This repository is built in stages. Phase 1 (camera) and Stage A (object
detection) are done.

This folder (`device/`) is the Python device app. The repository root holds the
Theia website, which is synced with Lovable. Run every command below from inside
`device/`.

## Setup (Windows, Python 3.11)

```cmd
cd device
py -3.11 -m venv venv
venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python setup_models.py
```

`setup_models.py` downloads the voice models and the detector (about 750 MB
in all), builds the detector's vocabulary and generates the warning phrases.
It takes several minutes and only needs to run once.

### The brain (free, runs on this laptop)

For conversation Theia uses Gemma 3 (4B), a free AI model that runs on the
laptop through Ollama. It sees the camera photo, speaks English and Hindi,
and nothing leaves the computer.

1. Install Ollama from https://ollama.com (it starts by itself in the background).
2. Run `python setup_models.py` again; it downloads the model (about 3.3 GB).

Without Ollama, Theia still warns about hazards, describes what it sees, and
answers "what's around me?", "who's here?" and "what time is it?".

Optional: `BRAIN = "claude"` in `config.py` uses Claude instead (smarter, but
paid; needs an API key from https://console.anthropic.com set with
`setx ANTHROPIC_API_KEY "your-key-here"`, never stored in this project).

## Run

```cmd
cd device
venv\Scripts\activate
python main.py
```

## Web mode: the live demo on the website

The website's `/live` page uses this laptop as Theia's engine. Visitors need
the server address and your access code; one visitor at a time.

One-off setup: install Cloudflare's free tunnel tool.

```cmd
winget install --id Cloudflare.cloudflared
```

Each time you want the demo online, open **two** terminals.

Terminal 1, the Theia server (pick your own secret code, 8+ characters):

```cmd
cd "D:\mini project\Theia\device"
set THEIA_ACCESS_CODE=pick-a-long-secret
venv\Scripts\python.exe -m server
```

Wait for `Theia is ready on port 8000.`

Terminal 2, the tunnel:

```cmd
cloudflared tunnel --url http://localhost:8000
```

It prints an address like `https://something-random.trycloudflare.com`. That
address changes every time you start the tunnel. Visitors open
`https://<your-site>/live`, paste the address, type the access code and press
**Start Theia**. You can also share
`https://<your-site>/live?server=something-random.trycloudflare.com` so the
address is filled in.

To stop: press Ctrl+C in both terminals. When the server is off, the page says
Theia is offline. The desktop app (`python main.py`) and the server can't use
the camera models at the same time, so run one or the other.

## Controls

| Key            | Action                                   |
|----------------|------------------------------------------|
| `Space` (hold) | Talk to Theia; release when you're done  |
| `S`            | Save a timestamped snapshot to `captured_images/` |
| `Q` / `ESC`    | Quit                                     |
| Window `X`     | Quit                                     |

If the camera won't open, check *Windows Settings → Privacy & security → Camera*,
or set `CAMERA_INDEX = 1` in `config.py`.

## Project structure

```
main.py                  Live feed, overlays, key controls
config.py                All settings in one place
camera/camera_manager.py Reusable Camera class (no display code)
vision/detector.py       YOLOE detection + tracking
vision/vocabulary.py     The ~160 things Theia looks for (doors, stairs, poles...)
vision/prepare_vocabulary.py  Builds the detector from the vocabulary
vision/appearance.py     Clothing colours of people
vision/depth.py          Rough depth (Depth Anything V2 Small)
vision/describe.py       Box -> position, nearness and closeness
vision/view_check.py     Is the image too dark or the lens covered?
display/topdown.py       Top-down panel next to the camera image
persona/persona.py       How Theia talks: greetings, descriptions, warnings
alerts/announcer.py      What to say about the scene, and when
alerts/view_monitor.py   Says when Theia can't see, and when it can again
voice/engines.py         Kokoro, Piper and Windows voice behind one interface
voice/speaker.py         Speech threads, hazard interruption, warning cache, chimes
listening/recorder.py    Microphone recording while the talk key is held
listening/transcriber.py Speech to text with faster-whisper (English, Hindi, ...)
listening/push_to_talk.py Hold-Space detection (only while Theia's window is in front)
listening/listener.py    Key -> recording -> text, on a background thread
conversation/local.py    Offline answers: what's around, who's here, the time
conversation/brain.py    Theia's persona prompt, shared helpers, and the Claude brain
conversation/brain_local.py Free brain: Gemma 3 on the laptop through Ollama
conversation/companion.py Chooses online or offline, answers on a background thread
core/pipeline.py         Per-frame work shared by the desktop app and the web server
server/app.py            Web server for the /live page (WebSocket, access code)
server/session.py        One website visitor: same pipeline, voice and brain as desktop
server/web_player.py     Sends Theia's speech to the browser instead of the speakers
server/make_offline_clip.py Records the "Theia is offline" clip for the website
setup_models.py          One-off downloads, detector build, warning generation
world_state/state.py     Thread-safe current scene
tests/                   Smoke tests (python -m tests.test_stage_a,
                         python -m tests.test_stage_a_plus,
                         python -m tests.test_stage_b,
                         python -m tests.test_stage_c,
                         python -m tests.test_stage_d,
                         python -m tests.test_web_server <code> with the server running)
docs/decision_log.md     Design decisions and reasons
```

## Status

- [x] **Phase 1 – Camera integration** (live feed, FPS counter, snapshots)
- [x] **Stage A – Object detection** (YOLO26s with tracking, position and nearness,
      rough depth, smoothed boxes and a top-down view)
- [x] **Stage B – Voice output and safety alerts** (Kokoro voice, hazard warnings that
      interrupt, one announcement per object, camera and darkness warnings)
- [x] **Stage B+ – Better detection and voice** (YOLOE with ~160 everyday things,
      clothing colours, natural female voice in English and Hindi)
- [x] **Stage C – Speech recognition** (hold Space to talk, Whisper in English and Hindi,
      offline answers for what's around, who's here and the time)
- [x] **Stage D – Conversation** (friend-like answers using the camera photo, from a
      free local model by default or Claude optionally; English and Hindi; offline
      answers as a fallback)
- [x] **Web mode** – the `/live` page on the website: phone camera and microphone,
      Theia's voice from this laptop, access code, one visitor at a time
- [ ] Stage E – Voice navigation

Theia never recognises or identifies people. It only says that someone is there.
