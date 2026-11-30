"""
transcriber.py - Speech to text with faster-whisper.

    text, lang = transcriber.transcribe(audio)

audio is 16 kHz mono float32 (what the microphone recorder gives, and what
web mode will send from the browser). lang is the language Whisper heard,
e.g. "en" or "hi", so Theia can answer in the same language.

The GPU is tried first; if its libraries are missing or it runs out of
memory, Whisper falls back to the CPU with a smaller model so Theia can
still listen, just more slowly.
"""

import glob
import os
import sys

import numpy as np

import config

SAMPLE_RATE = 16000


def _add_cuda12_libraries() -> None:
    """Let faster-whisper find the CUDA 12 libraries installed by pip.

    PyTorch here uses CUDA 13, but faster-whisper (CTranslate2) needs
    CUDA 12's cuBLAS and cuDNN. The nvidia-*-cu12 pip packages provide them,
    in folders Windows doesn't search by default.
    """
    site = os.path.join(sys.prefix, "Lib", "site-packages", "nvidia")
    for folder in glob.glob(os.path.join(site, "*", "bin")):
        os.add_dll_directory(folder)
        os.environ["PATH"] = folder + os.pathsep + os.environ.get("PATH", "")


class Transcriber:
    def __init__(self) -> None:
        from faster_whisper import WhisperModel

        _add_cuda12_libraries()
        root = os.path.join(config.MODELS_DIR, "whisper")
        try:
            self.model = WhisperModel(config.WHISPER_MODEL, device="cuda",
                                      compute_type="float16", download_root=root)
            # Missing GPU libraries only show up on first use, so try it now.
            self._run(np.zeros(SAMPLE_RATE, np.float32))
            self.device = "cuda"
        except Exception as error:
            print(f"Listening on the GPU failed ({error}); using the CPU.")
            self.model = WhisperModel(config.WHISPER_CPU_MODEL, device="cpu",
                                      compute_type="int8", download_root=root)
            self.device = "cpu"
        self.model_name = config.WHISPER_MODEL if self.device == "cuda" else config.WHISPER_CPU_MODEL

    def _run(self, audio: np.ndarray):
        segments, info = self.model.transcribe(
            audio,
            beam_size=1,           # greedy decoding: much faster, nearly as accurate
            vad_filter=True,       # skip silence before and after speech
            language=None,         # detect the language
        )
        text = " ".join(s.text.strip() for s in segments)  # segments are generated lazily
        return text.strip(), info.language

    def transcribe(self, audio: np.ndarray) -> tuple[str, str]:
        if len(audio) < SAMPLE_RATE * config.MIN_SPEECH_S:
            return "", "en"  # a tap of the key, not speech
        return self._run(audio.astype(np.float32))
