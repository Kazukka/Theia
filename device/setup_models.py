"""
setup_models.py - Everything Theia needs downloaded or prepared, in one go.

  1. Voice models: Kokoro (model + voices) and the Piper fallback voices.
  2. The detector: YOLOE with Theia's vocabulary built in
     (see vision/prepare_vocabulary.py).
  3. The warning phrases, generated once so they play instantly.
  4. The local brain (Gemma 3 through Ollama), if Ollama is installed.

Run from the device folder (again after changing the voice or vocabulary):
    venv\\Scripts\\python.exe setup_models.py

Files already present are skipped. The first run downloads about 750 MB and
takes several minutes; after that Theia runs offline, except for the online
features added in later stages.
"""

import os
import time
import urllib.request

import config

KOKORO_RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
PIPER_VOICES = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
PIPER_PATHS = {  # file name -> folder in the Piper voices repository
    "en_US-hfc_female-medium": "en/en_US/hfc_female/medium/",
    "hi_IN-priyamvada-medium": "hi/hi_IN/priyamvada/medium/",
}


def voice_files() -> dict[str, str]:
    """Local path -> download URL for every voice file."""
    files = {
        config.KOKORO_MODEL: KOKORO_RELEASE + "kokoro-v1.0.int8.onnx",
        config.KOKORO_VOICES: KOKORO_RELEASE + "voices-v1.0.bin",
    }
    for _, _, piper_path in config.VOICES.values():
        name = os.path.basename(piper_path).removesuffix(".onnx")
        url = PIPER_VOICES + PIPER_PATHS[name] + name + ".onnx"
        files[piper_path] = url
        files[piper_path + ".json"] = url + ".json"
    return files


def download(url: str, path: str) -> None:
    partial = path + ".part"  # renamed only when complete, so a cut download isn't used
    print(f"Downloading {os.path.basename(path)} ...")
    urllib.request.urlretrieve(url, partial)
    os.replace(partial, path)
    print(f"  {os.path.getsize(path) / 1e6:.1f} MB")


def main() -> None:
    os.makedirs(config.MODELS_DIR, exist_ok=True)

    print("== 1. Voice models")
    for path, url in voice_files().items():
        if os.path.exists(path):
            print(f"Already have {os.path.basename(path)}")
        else:
            download(url, path)

    print("== 2. Detector")
    if os.path.exists(config.MODEL_PATH):
        print(f"Already have {os.path.basename(config.MODEL_PATH)} "
              "(delete it, or run python -m vision.prepare_vocabulary, to rebuild)")
    else:
        from vision import prepare_vocabulary
        prepare_vocabulary.main()
        os.chdir(config.APP_DIR)  # prepare_vocabulary works inside models/

    print("== 3. Warning phrases")
    from persona import persona
    from voice.engines import load_engine
    from voice.speaker import Speaker

    engine = load_engine()
    phrases = persona.fixed_phrases()
    print(f"Preparing {len(phrases)} warnings with {engine.name} "
          "(about two minutes with Kokoro the first time)...")
    started = time.perf_counter()
    Speaker(engine).prepare(phrases)
    print(f"Warnings ready in {time.perf_counter() - started:.0f} s.")

    print("== 4. Local brain")
    if config.BRAIN != "local":
        print(f"Skipped: BRAIN is '{config.BRAIN}' in config.py")
    else:
        try:
            import ollama
            client = ollama.Client(host=config.OLLAMA_HOST)
            print(f"Downloading {config.LOCAL_MODEL} through Ollama (about 3.3 GB the first time)...")
            last = None
            for progress in client.pull(config.LOCAL_MODEL, stream=True):
                if progress.status != last:  # print each step once, not every byte
                    print(f"  {progress.status}")
                    last = progress.status
        except Exception as error:
            print(f"Ollama isn't available ({error}).")
            print("Install it from https://ollama.com, then run this script again.")
    print("Setup complete.")


if __name__ == "__main__":
    main()
