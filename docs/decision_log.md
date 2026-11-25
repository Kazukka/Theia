# Decision Log – Theia

| Decision | Reason | Alternatives considered |
|----------|--------|-------------------------|
| Use Python 3.11 instead of 3.14 | AI libraries planned for later phases (PyTorch, YOLO/Ultralytics, DeepFace, Whisper) publish tested wheels for 3.11; very new versions like 3.14 often lack prebuilt packages. | Python 3.14 (newest, but poor AI library support); Python 3.10/3.12 |
| Use a virtual environment (`venv`) | Keeps project packages isolated from the system Python, makes setup reproducible via `requirements.txt`, and avoids version clashes with other projects. | Installing globally; Conda environments |
| Use the DirectShow backend (`cv2.CAP_DSHOW`) on Windows, with fallback to default | DirectShow usually opens webcams faster on Windows and applies resolution settings reliably. The fallback keeps the app working if DirectShow fails. | Default backend only (MSMF on Windows: slower startup on some laptops); MSMF explicitly |
| Separate `camera` module with a `Camera` class | Keeps camera logic apart from display code, so the same class can feed frames to YOLO in Phase 2 without changes. Also easier to test and explain. | Putting all camera code directly in `main.py` |
| Keep all settings in `config.py` | One place to change camera index, resolution, window name and folders; no "magic numbers" scattered across files. | Hard-coded values in each file; JSON/YAML config file; command-line arguments |
