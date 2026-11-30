"""
download_models.py - Fetch the voice models once, so Theia can speak offline,
and generate the fixed warning phrases so the app starts quickly.

Run from the device folder:
    venv\Scripts\python.exe -m voice.download_models

Files already present are skipped. Generating the warnings takes about two
minutes with Kokoro the first time; after that they load from voice_cache/.
"""

import os
import urllib.request

import config

KOKORO_RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
PIPER_VOICES = "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_GB/alan/medium/"

FILES = {
    config.KOKORO_MODEL: KOKORO_RELEASE + "kokoro-v1.0.int8.onnx",
    config.KOKORO_VOICES: KOKORO_RELEASE + "voices-v1.0.bin",
    config.PIPER_VOICE: PIPER_VOICES + "en_GB-alan-medium.onnx",
    config.PIPER_VOICE + ".json": PIPER_VOICES + "en_GB-alan-medium.onnx.json",
}


def download(url: str, path: str) -> None:
    partial = path + ".part"  # renamed only when complete, so a cut download isn't used
    print(f"Downloading {os.path.basename(path)} ...")
    urllib.request.urlretrieve(url, partial)
    os.replace(partial, path)
    print(f"  {os.path.getsize(path) / 1e6:.1f} MB")


def main() -> None:
    os.makedirs(config.MODELS_DIR, exist_ok=True)
    for path, url in FILES.items():
        if os.path.exists(path):
            print(f"Already have {os.path.basename(path)}")
        else:
            download(url, path)
    print("Voice models ready.")

    # Imported here: the engines need the files downloaded above.
    import time

    from persona import persona
    from voice.engines import load_engine
    from voice.speaker import Speaker

    engine = load_engine()
    phrases = persona.fixed_phrases(config.USEFUL_CLASSES)
    print(f"Preparing {len(phrases)} warnings with {engine.name}...")
    started = time.perf_counter()
    Speaker(engine).prepare(phrases)
    print(f"Warnings ready in {time.perf_counter() - started:.0f} s.")


if __name__ == "__main__":
    main()
