"""
make_offline_clip.py - Record the "Theia is offline" message for the website.

The /live page plays this clip itself when it loses the connection to the
server, so silence is never mistaken for a clear path. It is generated once
in Theia's own voice and saved in the website's public folder.

Run from the device folder:
    venv\Scripts\python.exe -m server.make_offline_clip
"""

import os

import config
from persona import persona
from voice.engines import load_engine
from voice.speaker import _write_wav

OUTPUT = os.path.join(config.APP_DIR, "..", "public", "theia-offline.wav")


def main() -> None:
    engine = load_engine()
    samples, rate = engine.synthesize(persona.OFFLINE_CLIP)
    _write_wav(OUTPUT, samples, rate)
    print(f"Saved {os.path.abspath(OUTPUT)} ({len(samples) / rate:.1f} s, {engine.name}).")


if __name__ == "__main__":
    main()
