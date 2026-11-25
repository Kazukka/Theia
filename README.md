# Theia – AI Visual Companion

Theia is a third-year engineering mini project: an AI visual companion for blind
and visually impaired people. It is planned to use a camera to understand the
surroundings and describe them to the user out loud.

This repository is built in phases. **Phase 1** covers camera integration only.

## Setup (Windows, Python 3.11)

```cmd
py -3.11 -m venv venv
venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Run

```cmd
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
docs/decision_log.md     Design decisions and reasons
```

## Status

- [x] **Phase 1 – Camera integration** (live feed, FPS counter, snapshots)
- [ ] Later phases: object detection, face recognition, speech input, scene description, text-to-speech
