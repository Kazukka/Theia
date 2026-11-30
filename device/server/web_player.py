"""
web_player.py - Plays Theia's speech in the visitor's browser.

It has the same three methods as the laptop's SoundDevicePlayer, so the
normal Speaker (voice/speaker.py) drives it unchanged: queueing, hazard
interruption and caching all work exactly as on the desktop.

play() sends the caption and the audio (WAV) to the browser and remembers
how long the clip lasts, so the Speaker paces the next clip like it would
on real speakers. stop() tells the browser to stop playing at once.
"""

import json
import time

import numpy as np

from voice.speaker import wav_bytes

AUDIO = b"\x03"  # first byte of a binary message that carries speech audio


class WebPlayer:
    def __init__(self, send) -> None:
        self.send = send   # thread-safe "send this message to the browser"
        self.until = 0.0

    def play(self, samples: np.ndarray, rate: int, text: str = "") -> None:
        self.send(json.dumps({"type": "speech", "text": text}))
        self.send(AUDIO + wav_bytes(samples, rate))
        self.until = time.monotonic() + len(samples) / rate

    def is_playing(self) -> bool:
        return time.monotonic() < self.until

    def stop(self) -> None:
        self.send(json.dumps({"type": "stop"}))
        self.until = 0.0
