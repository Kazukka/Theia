"""
session.py - One website visitor talking to Theia.

Everything here reuses the desktop modules: the same Pipeline (warnings and
descriptions), Speaker (with a WebPlayer instead of speakers), Transcriber
and Companion (brain). Only where the frames and the sound come from and go
to is different.

Frames and audio are handled in memory and never saved.
"""

import json
from datetime import datetime

import cv2
import numpy as np

import config
from conversation.companion import Companion
from core.pipeline import Pipeline
from listening.transcriber import SAMPLE_RATE
from persona import persona
from server.web_player import WebPlayer
from voice.speaker import Speaker


class Session:
    def __init__(self, shared, send) -> None:
        """shared: the models loaded once at server start; send: thread-safe sender."""
        self.shared = shared
        self.send = send
        self.speaker = Speaker(shared.engine, WebPlayer(send))
        self.speaker.cache = shared.warnings  # pre-generated warning audio
        self.speaker.start()
        # Never the diary: website visitors are not the user.
        self.companion = Companion(self.speaker, remember=False)
        shared.models.detector.reset_tracking()  # don't inherit the last visitor's objects
        self.pipeline = Pipeline(shared.models, self.speaker, log=print)
        self.companion.watcher = self.pipeline.watcher   # "tell me when you see..."
        self.talking = False
        self.audio: list[np.ndarray] = []
        self.last_frame = None
        self.last_scene = None

    def greet(self) -> None:
        self.speaker.say(persona.web_greeting())

    # ---------------- Camera ----------------

    def process_frame(self, jpeg: bytes) -> None:
        """Decode one JPEG frame from the browser and run it through the pipeline."""
        frame = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            return  # not a valid image: ignore it
        self.last_scene = self.pipeline.process(frame, user_talking=self.talking)
        self.last_frame = frame

    # ---------------- Push-to-talk ----------------

    def talk_start(self) -> None:
        self.talking = True
        self.audio = []
        self.companion.cancel()     # drop an answer that is still coming
        self.speaker.interrupt()    # and stop talking over the user

    def add_audio(self, pcm16: bytes) -> None:
        """A chunk of 16 kHz mono 16-bit audio from the browser's microphone."""
        if not self.talking:
            return
        if sum(len(a) for a in self.audio) >= SAMPLE_RATE * config.MAX_SPEECH_S:
            return  # long enough: ignore the rest
        self.audio.append(np.frombuffer(pcm16, dtype="<i2").astype(np.float32) / 32768)

    def talk_end(self) -> None:
        """Transcribe what was said and answer it (call from a worker thread)."""
        self.talking = False
        audio = np.concatenate(self.audio) if self.audio else np.zeros(0, np.float32)
        self.audio = []
        text, lang = self.shared.transcriber.transcribe(audio)
        self.send(json.dumps({"type": "heard", "text": text}))
        if self.last_frame is None:
            self.speaker.say(persona.NOTHING_RECOGNISED)
            return
        self.companion.respond(text, lang, self.last_frame, self.last_scene)

    def close(self) -> None:
        self.companion.cancel()
        self.speaker.close()
        self.audio = []
        self.last_frame = None


def now_text() -> str:
    return datetime.now().strftime("%H:%M:%S")
