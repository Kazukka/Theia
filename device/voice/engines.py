"""
engines.py - Text-to-speech engines behind one small interface.

Every engine turns text into audio samples:
    samples, sample_rate = engine.synthesize("Hello")
samples is a 1-D float32 numpy array between -1 and 1.

Playing the audio is NOT done here (see speaker.py), so the same engines can
later produce audio for the web page instead of the laptop speakers.

load_engine() tries the engines in config.TTS_ENGINES order and returns the
first one that loads, so a missing model file never leaves Theia silent.
"""

import os
import tempfile
import wave

import numpy as np

import config


class KokoroEngine:
    """Kokoro-82M through kokoro-onnx. Best quality; runs on the CPU."""
    name = "Kokoro"

    def __init__(self) -> None:
        from kokoro_onnx import Kokoro  # imported here so a missing package only skips this engine
        for path in (config.KOKORO_MODEL, config.KOKORO_VOICES):
            if not os.path.exists(path):
                raise FileNotFoundError(f"{path} (run: python -m voice.download_models)")
        self.model = Kokoro(config.KOKORO_MODEL, config.KOKORO_VOICES)

    def synthesize(self, text: str) -> tuple[np.ndarray, int]:
        samples, rate = self.model.create(text, voice=config.KOKORO_VOICE,
                                          speed=config.SPEECH_SPEED, lang=config.KOKORO_LANG)
        return samples.astype(np.float32), rate


class PiperEngine:
    """Piper. Slightly less natural than Kokoro, but fast and light."""
    name = "Piper"

    def __init__(self) -> None:
        from piper import PiperVoice, SynthesisConfig
        if not os.path.exists(config.PIPER_VOICE):
            raise FileNotFoundError(f"{config.PIPER_VOICE} (run: python -m voice.download_models)")
        self.voice = PiperVoice.load(config.PIPER_VOICE)
        # Piper's speed setting is "length": bigger = slower, so invert it.
        self.syn_config = SynthesisConfig(length_scale=1.0 / config.SPEECH_SPEED)

    def synthesize(self, text: str) -> tuple[np.ndarray, int]:
        chunks = list(self.voice.synthesize(text, syn_config=self.syn_config))
        rate = chunks[0].sample_rate
        audio = np.concatenate([c.audio_int16_array for c in chunks])
        return audio.astype(np.float32) / 32768, rate


class Pyttsx3Engine:
    """The voice built into Windows (SAPI). Always there, but robotic.

    pyttsx3 can't hand back samples directly, so it writes a temporary WAV
    file which we read back and delete straight away.

    A fresh pyttsx3 engine is made for every sentence: on Windows, reusing one
    engine makes the second runAndWait() hang forever.
    """
    name = "Windows voice (pyttsx3)"

    def __init__(self) -> None:
        import pyttsx3
        self.pyttsx3 = pyttsx3
        pyttsx3.init().stop()  # fail here, not mid-sentence, if SAPI is missing

    def synthesize(self, text: str) -> tuple[np.ndarray, int]:
        handle, path = tempfile.mkstemp(suffix=".wav")
        os.close(handle)
        try:
            engine = self.pyttsx3.init()
            engine.save_to_file(text, path)
            engine.runAndWait()
            engine.stop()
            del engine
            with wave.open(path, "rb") as wav:
                rate = wav.getframerate()
                channels = wav.getnchannels()
                audio = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16)
        finally:
            os.remove(path)
        if channels > 1:
            audio = audio.reshape(-1, channels).mean(axis=1)
        return audio.astype(np.float32) / 32768, rate


ENGINES = {"kokoro": KokoroEngine, "piper": PiperEngine, "pyttsx3": Pyttsx3Engine}


def load_engine(order: list[str] | None = None):
    """Return the first engine in `order` that loads, explaining any it skipped."""
    for key in order or config.TTS_ENGINES:
        try:
            return ENGINES[key]()
        except Exception as error:  # any failure just moves on to the next engine
            print(f"Voice: {key} unavailable ({error}); trying the next one.")
    raise RuntimeError("No text-to-speech engine could be loaded.")
