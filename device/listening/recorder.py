"""
recorder.py - Records the microphone while the talk key is held.

    recorder.start()
    ... user speaks ...
    audio = recorder.stop()   # 16 kHz mono float32

Audio is kept in memory only, never saved to disk.
"""

import threading

import numpy as np

import config
from listening.transcriber import SAMPLE_RATE


class Recorder:
    def __init__(self) -> None:
        import sounddevice
        self.sd = sounddevice
        self.stream = None
        self.chunks: list[np.ndarray] = []
        self.lock = threading.Lock()

    @property
    def recording(self) -> bool:
        return self.stream is not None

    def start(self) -> None:
        if self.stream is not None:
            return
        self.chunks = []
        self.stream = self.sd.InputStream(samplerate=SAMPLE_RATE, channels=1,
                                          dtype="float32", callback=self._on_audio)
        self.stream.start()

    def _on_audio(self, data, frames, time_info, status) -> None:
        # Called by sounddevice on its own thread for every block of audio.
        with self.lock:
            if sum(len(c) for c in self.chunks) < SAMPLE_RATE * config.MAX_SPEECH_S:
                self.chunks.append(data[:, 0].copy())

    def stop(self) -> np.ndarray:
        if self.stream is None:
            return np.zeros(0, np.float32)
        self.stream.stop()
        self.stream.close()
        self.stream = None
        with self.lock:
            audio = np.concatenate(self.chunks) if self.chunks else np.zeros(0, np.float32)
            self.chunks = []
        return audio
