"""
listener.py - Push-to-talk from key to text.

Holding the talk key: Theia stops talking, a short rising chime plays, and
the microphone records. Releasing it: a falling chime, then the recording is
transcribed on a background thread (the camera loop never waits), and the
result appears in heard().
"""

import queue
import threading
import time
from dataclasses import dataclass

from listening.push_to_talk import PushToTalk
from listening.recorder import Recorder
from listening.transcriber import SAMPLE_RATE, Transcriber


@dataclass(frozen=True)
class Heard:
    text: str
    lang: str        # e.g. "en", "hi"
    seconds: float   # how long transcription took


class Listener:
    def __init__(self, transcriber: Transcriber, speaker, on_start=lambda: None) -> None:
        self.transcriber = transcriber
        self.speaker = speaker
        self.on_start = on_start  # e.g. stop an answer that is still coming
        self.recorder = Recorder()
        self.results: queue.Queue[Heard] = queue.Queue()
        self.busy = False  # True while recording or transcribing
        self.keys = PushToTalk(self.start_listening, self.stop_listening)

    def start(self) -> None:
        self.keys.start()

    def close(self) -> None:
        self.keys.close()
        self.recorder.stop()

    def start_listening(self) -> None:
        self.busy = True
        self.on_start()
        self.speaker.interrupt()        # don't talk over the user
        self.speaker.chime(rising=True)
        self.recorder.start()

    def stop_listening(self) -> None:
        audio = self.recorder.stop()
        self.speaker.chime(rising=False)
        threading.Thread(target=self._transcribe, args=(audio,), daemon=True).start()

    def _transcribe(self, audio) -> None:
        try:
            started = time.perf_counter()
            text, lang = self.transcriber.transcribe(audio)
            if text:
                self.results.put(Heard(text, lang, time.perf_counter() - started))
            elif len(audio) >= SAMPLE_RATE // 2:
                self.results.put(Heard("", lang, time.perf_counter() - started))  # spoke, but nothing understood
        except Exception as error:
            print(f"Listening error: {error}")
        finally:
            self.busy = False

    def heard(self) -> list[Heard]:
        """Everything transcribed since the last call (usually zero or one)."""
        out = []
        while not self.results.empty():
            out.append(self.results.get_nowait())
        return out
