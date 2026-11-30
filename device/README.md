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
python -m voice.download_models
```

The last command downloads the voice models (about 185 MB) and generates the
warning phrases (about two minutes with Kokoro). It only needs to run once.

## Run

```cmd
cd device
venv\Scripts\activate
python main.py
```

## Controls

| Key            | Action                                   |
|----------------|------------------------------------------|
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
vision/detector.py       YOLO detection + tracking
vision/depth.py          Rough depth (Depth Anything V2 Small)
vision/describe.py       Box -> position, nearness and closeness
vision/view_check.py     Is the image too dark or the lens covered?
display/topdown.py       Top-down panel next to the camera image
persona/persona.py       How Theia talks: greetings, descriptions, warnings
alerts/announcer.py      What to say about the scene, and when
alerts/view_monitor.py   Says when Theia can't see, and when it can again
voice/engines.py         Kokoro, Piper and Windows voice behind one interface
voice/speaker.py         Speech threads, hazard interruption, warning cache
voice/download_models.py One-off model download and warning generation
world_state/state.py     Thread-safe current scene
tests/                   Smoke tests (python -m tests.test_stage_a,
                         python -m tests.test_stage_a_plus,
                         python -m tests.test_stage_b)
docs/decision_log.md     Design decisions and reasons
```

## Status

- [x] **Phase 1 – Camera integration** (live feed, FPS counter, snapshots)
- [x] **Stage A – Object detection** (YOLO26s with tracking, position and nearness,
      rough depth, smoothed boxes and a top-down view)
- [x] **Stage B – Voice output and safety alerts** (Kokoro voice, hazard warnings that
      interrupt, one announcement per object, camera and darkness warnings)
- [ ] Stage C – Speech recognition (push-to-talk)
- [ ] Stage D – Conversation

Theia never recognises or identifies people. It only says that someone is there.
