"""
prepare_vocabulary.py - Build Theia's detection model from vision/vocabulary.py.

YOLOE needs a text encoder (MobileCLIP, ~250 MB) to turn the names in the
vocabulary into something it can search for. We do that once here and save
a model with the vocabulary built in, so the app loads in a fraction of a
second and never needs the encoder or the internet.

Run from the device folder (again after changing vocabulary.py):
    venv\\Scripts\\python.exe -m vision.prepare_vocabulary
"""

import os
import time

import config
from vision.vocabulary import VOCABULARY


def main() -> None:
    from ultralytics import YOLOE

    os.makedirs(config.MODELS_DIR, exist_ok=True)
    # Ultralytics downloads the base model and the text encoder into the
    # current folder, so work inside models/ to keep them out of git.
    os.chdir(config.MODELS_DIR)
    started = time.perf_counter()
    print(f"Building the detector for {len(VOCABULARY)} things "
          "(downloads ~280 MB the first time)...")
    model = YOLOE(config.YOLOE_BASE)
    model.set_classes(VOCABULARY, model.get_text_pe(VOCABULARY))
    model.save(config.MODEL_PATH)
    print(f"Saved {os.path.basename(config.MODEL_PATH)} in {time.perf_counter() - started:.0f} s.")


if __name__ == "__main__":
    main()
