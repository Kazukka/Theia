"""
make_assets.py - Build the files the website's in-browser demo (/demo) needs.

  public/models/theia-yoloe.onnx   Theia's detector (YOLOE-26s with the
                                   vocabulary built in), ONNX for the browser.
  public/models/theia-labels.json  The detector's class names, in order.
  public/voice/piper/              Every fixed warning and greeting, spoken by
  public/voice/kokoro/             each of Theia's two voices, so they play at
                                   once (mp3 files and manifest.json).

It reads from device/ (the model, the vocabulary, the persona and the voice)
but never writes there.

One-off setup (keeps device/venv unchanged):
    device\\venv\\Scripts\\python.exe -m pip install --target tools\\web-demo\\.pylib onnx onnxslim lameenc
Run from the repository root:
    device\\venv\\Scripts\\python.exe tools\\web-demo\\make_assets.py
"""

import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEVICE = os.path.join(ROOT, "device")
PYLIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".pylib")
MODELS_OUT = os.path.join(ROOT, "public", "models")
VOICE_OUT = os.path.join(ROOT, "public", "voice")

sys.path.insert(0, DEVICE)
sys.path.append(PYLIB)  # after the venv, so the venv's own packages win
os.environ.setdefault("YOLO_AUTOINSTALL", "false")  # never pip-install into device/venv
os.environ.setdefault("YOLO_OFFLINE", "true")

import config  # noqa: E402  (device/config.py)
from persona import persona  # noqa: E402
from vision.vocabulary import VOCABULARY  # noqa: E402

# Spoken by the browser demo in addition to persona.fixed_phrases().
WEB_PHRASES = [
    *persona.WEB_GREETINGS,
    persona.NOTHING_RECOGNISED,
    persona.NOBODY_VISIBLE,
    "Sorry, I didn't catch that. Hold the talk button while you speak.",
    "Bye for now. Take care.",
]


def export_detector() -> None:
    import numpy as np
    import onnx
    from onnx import TensorProto, helper, numpy_helper, utils
    from ultralytics import YOLOE, settings

    settings.update({"sync": False})
    os.makedirs(MODELS_OUT, exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        # Ultralytics writes the export next to the .pt, so work on a copy.
        pt = os.path.join(work, "theia.pt")
        shutil.copy(config.MODEL_PATH, pt)
        model = YOLOE(pt)
        if list(model.names.values()) != VOCABULARY:
            raise SystemExit("The detector is older than vision/vocabulary.py. "
                             "Run device\\venv\\Scripts\\python.exe -m vision.prepare_vocabulary first.")
        full = model.export(format="onnx", imgsz=640, dynamic=True, simplify=True,
                            opset=17, device="cpu")
        # Keep only the boxes and class scores; the browser has no use for the masks.
        boxes_only = os.path.join(work, "boxes.onnx")
        utils.extract_model(full, boxes_only, ["images"], ["output0"])

        # Store the weights as 16-bit floats with a Cast back to 32-bit in front
        # of each: the file is half the size (the host limits files to 25 MB)
        # and the maths still runs in 32-bit everywhere.
        graph = onnx.load(boxes_only)
        casts = []
        for init in list(graph.graph.initializer):
            if init.data_type != TensorProto.FLOAT:
                continue
            values = numpy_helper.to_array(init)
            if values.size < 16:
                continue
            half = numpy_helper.from_array(values.astype(np.float16), init.name + "_fp16")
            graph.graph.initializer.remove(init)
            graph.graph.initializer.append(half)
            casts.append(helper.make_node("Cast", [half.name], [init.name],
                                          to=TensorProto.FLOAT, name="cast_" + init.name))
        for node in reversed(casts):
            graph.graph.node.insert(0, node)
        onnx.checker.check_model(graph)
        out = os.path.join(MODELS_OUT, "theia-yoloe.onnx")
        onnx.save(graph, out)

    with open(os.path.join(MODELS_OUT, "theia-labels.json"), "w", encoding="utf-8") as f:
        json.dump(list(model.names.values()), f, indent=1)
    print(f"Detector: {os.path.getsize(out) / 1e6:.1f} MB, {len(model.names)} things.")


def record_voice(engine, folder: str) -> None:
    import lameenc
    import numpy as np

    out = os.path.join(VOICE_OUT, folder)
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)
    phrases = list(dict.fromkeys(persona.fixed_phrases() + WEB_PHRASES))
    manifest = {}
    for i, text in enumerate(phrases):
        samples, rate = engine.synthesize(text)
        encoder = lameenc.Encoder()
        encoder.set_bit_rate(48)
        encoder.set_in_sample_rate(rate)
        encoder.set_channels(1)
        encoder.set_quality(2)
        pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
        name = f"{i:03d}.mp3"
        with open(os.path.join(out, name), "wb") as f:
            f.write(encoder.encode(pcm) + encoder.flush())
        manifest[text] = name
    with open(os.path.join(out, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1, ensure_ascii=False)
    size = sum(os.path.getsize(os.path.join(out, n)) for n in manifest.values())
    print(f"Voice: {len(manifest)} phrases, {size / 1e6:.1f} MB ({engine.name}).")


if __name__ == "__main__":
    from voice.engines import KokoroEngine, PiperEngine

    export_detector()
    # The same voice files the desktop app uses (English, female).
    record_voice(PiperEngine(), "piper")
    record_voice(KokoroEngine(), "kokoro")
