"""
speaker.py - Theia's mouth: speaks on its own threads so the camera never waits.

Two worker threads:
  - the synth thread turns queued text into audio, one sentence at a time,
    so the first sentence can play while the next is still being generated;
  - the play thread plays the audio.

Hazards interrupt. Every call to alert() starts a new "generation": anything
queued or playing from an older generation is stopped and thrown away, and
the warning plays next. Warnings are generated in advance (prepare()) and
kept in memory and on disk, so they start almost instantly.
"""

import hashlib
import io
import os
import queue
import re
import threading
import time
import wave

import numpy as np

import config


class SoundDevicePlayer:
    """Plays audio on the laptop's speakers or headphones."""

    def __init__(self) -> None:
        import sounddevice
        self.sd = sounddevice

    def play(self, samples: np.ndarray, rate: int, text: str = "") -> None:
        self.sd.play(samples, rate)  # returns at once; audio plays in the background

    def is_playing(self) -> bool:
        try:
            return self.sd.get_stream().active
        except RuntimeError:  # nothing has been played yet
            return False

    def stop(self) -> None:
        self.sd.stop()


def split_sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


class Speaker:
    def __init__(self, engine, player=None, cache_dir: str = config.VOICE_CACHE_DIR) -> None:
        self.engine = engine
        self.player = player or SoundDevicePlayer()
        self.cache_dir = cache_dir
        self.cache: dict[str, tuple[np.ndarray, int]] = {}  # text -> audio, for warnings

        self.generation = 0
        self.lock = threading.Lock()
        self.texts: queue.Queue = queue.Queue()   # (generation, text, language, time asked)
        self.audio: queue.Queue = queue.Queue()   # (generation, samples, rate, text, time asked)
        self.synthesizing = False
        self.playing = False
        self.stopping = threading.Event()

        self.last_text = ""           # shown as a caption on screen
        self.played_generation = 0    # generation of the last clip handed to the player
        self.last_latency = None      # seconds from say()/alert() to its first sound

    # ---------------- Public ----------------

    def prepare(self, phrases: list[str], lang: str = "en") -> None:
        """Generate (or load from disk) audio for fixed phrases, e.g. warnings."""
        os.makedirs(self.cache_dir, exist_ok=True)
        for text in phrases:
            path = os.path.join(self.cache_dir, self._cache_name(text, lang))
            if os.path.exists(path):
                self.cache[text] = _read_wav(path)
            else:
                samples, rate = self.engine.synthesize(text, lang)
                _write_wav(path, samples, rate)
                self.cache[text] = (samples, rate)

    def start(self) -> None:
        threading.Thread(target=self._synth_loop, daemon=True, name="tts-synth").start()
        threading.Thread(target=self._play_loop, daemon=True, name="tts-play").start()

    def say(self, text: str, lang: str = "en") -> None:
        """Queue an ordinary sentence. It waits its turn."""
        self.texts.put((self.generation, text, lang, time.perf_counter()))

    def alert(self, text: str, lang: str = "en") -> None:
        """Say a warning now: stop current speech and drop everything queued."""
        asked = time.perf_counter()
        with self.lock:
            self.generation += 1
            generation = self.generation
            _drain(self.texts)
            _drain(self.audio)
            if text in self.cache:
                samples, rate = self.cache[text]
                self.audio.put((generation, samples, rate, text, asked))
            else:
                self.texts.put((generation, text, lang, asked))

    def interrupt(self) -> None:
        """Stop talking now and forget everything queued (e.g. the user starts speaking)."""
        with self.lock:
            self.generation += 1
            _drain(self.texts)
            _drain(self.audio)

    def chime(self, rising: bool) -> None:
        """A short two-note chime: rising = "I'm listening", falling = "got it"."""
        rate = 24000
        notes = (660, 880) if rising else (880, 660)
        t = np.arange(int(rate * 0.08)) / rate
        fade = np.minimum(1, np.minimum(t, t[::-1]) * 200)  # soft edges, no clicks
        tone = np.concatenate([0.25 * np.sin(2 * np.pi * f * t) * fade for f in notes])
        self.audio.put((self.generation, tone.astype(np.float32), rate, "", None))

    def is_idle(self) -> bool:
        return (self.texts.empty() and self.audio.empty()
                and not self.synthesizing and not self.playing)

    def wait_until_idle(self, timeout: float) -> bool:
        """Block until everything queued has been spoken (used for goodbye)."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if self.is_idle():
                return True
            time.sleep(0.05)
        return False

    def close(self) -> None:
        self.stopping.set()
        self.player.stop()

    # ---------------- Worker threads ----------------

    def _synth_loop(self) -> None:
        while not self.stopping.is_set():
            try:
                generation, text, lang, asked = self.texts.get(timeout=0.1)
            except queue.Empty:
                continue
            self.synthesizing = True
            try:
                if text in self.cache:
                    pieces = [text]
                else:
                    pieces = split_sentences(text)
                for piece in pieces:
                    if generation != self.generation:
                        break  # a warning came in; this text is no longer wanted
                    if piece in self.cache:
                        samples, rate = self.cache[piece]
                    else:
                        samples, rate = self.engine.synthesize(piece, lang)
                    self.audio.put((generation, samples, rate, piece, asked))
                    asked = None  # latency is measured for the first sentence only
            except Exception as error:  # a voice error must not kill the thread
                print(f"Voice error: {error}")
            finally:
                self.synthesizing = False

    def _play_loop(self) -> None:
        while not self.stopping.is_set():
            try:
                generation, samples, rate, text, asked = self.audio.get(timeout=0.1)
            except queue.Empty:
                continue
            if generation != self.generation:
                continue
            self.playing = True
            try:
                if generation != self.played_generation:
                    # First clip after a warning or interruption: make sure nothing
                    # older is still playing (the browser may still be playing it).
                    self.player.stop()
                    self.played_generation = generation
                self.player.play(samples, rate, text)
                if asked is not None:
                    self.last_latency = time.perf_counter() - asked
                if text:  # chimes have no text
                    self.last_text = text
                # Check every 20 ms whether a warning has replaced this speech.
                while self.player.is_playing():
                    if generation != self.generation or self.stopping.is_set():
                        self.player.stop()
                        break
                    time.sleep(0.02)
            except Exception as error:
                print(f"Audio playback error: {error}")
            finally:
                self.playing = False

    def _cache_name(self, text: str, lang: str) -> str:
        # The file name depends on the voice too, so changing voice regenerates.
        key = f"{self.engine.name}|{self.engine.voice_id(lang)}|{config.SPEECH_SPEED}|{text}"
        return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16] + ".wav"


def _drain(q: queue.Queue) -> None:
    while True:
        try:
            q.get_nowait()
        except queue.Empty:
            return


def _write_wav(path, samples: np.ndarray, rate: int) -> None:
    """Write 16-bit mono WAV to a file path or a file-like object."""
    pcm = (np.clip(samples, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(pcm.tobytes())


def wav_bytes(samples: np.ndarray, rate: int) -> bytes:
    """Audio as WAV file bytes, e.g. to send to a browser."""
    buffer = io.BytesIO()
    _write_wav(buffer, samples, rate)
    return buffer.getvalue()


def _read_wav(path: str) -> tuple[np.ndarray, int]:
    with wave.open(path, "rb") as wav:
        rate = wav.getframerate()
        pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16)
    return pcm.astype(np.float32) / 32768, rate
