"""
Web mode smoke test: talks to a running Theia server the way the /live page does.

Start the server first (in another terminal):
    set THEIA_ACCESS_CODE=local-test-code-123
    venv\\Scripts\\python.exe -m server
Then:
    venv\\Scripts\\python.exe -m tests.test_web_server local-test-code-123

Checks: a wrong code is refused; the right code gets "ready" and a spoken
greeting (caption + WAV audio); frames are acknowledged and produce speech;
a second visitor is refused while one is connected; push-to-talk audio
(generated speech, no microphone needed) is transcribed and answered.
"""

import asyncio
import io
import json
import sys
import time
import wave

import cv2
import numpy as np
import websockets

import config

URL = f"ws://127.0.0.1:{config.SERVER_PORT}/ws"


async def collect(ws, seconds: float) -> list:
    """Every message received in the next `seconds`."""
    out, end = [], time.monotonic() + seconds
    while (left := end - time.monotonic()) > 0:
        try:
            out.append(await asyncio.wait_for(ws.recv(), timeout=left))
        except asyncio.TimeoutError:
            break
    return out


def texts(messages) -> list[dict]:
    return [json.loads(m) for m in messages if isinstance(m, str)]


def audio_clips(messages) -> list[float]:
    """Durations (s) of the WAV clips received."""
    out = []
    for m in messages:
        if isinstance(m, bytes) and m[:1] == b"\x03":
            with wave.open(io.BytesIO(m[1:])) as wav:
                out.append(wav.getnframes() / wav.getframerate())
    return out


async def main(code: str) -> None:
    # 1. Wrong code is refused.
    async with websockets.connect(URL) as ws:
        await ws.send(json.dumps({"type": "hello", "code": "wrong"}))
        reply = json.loads(await ws.recv())
        assert reply == {"type": "error", "reason": "wrong_code"}, reply
    print("PASS wrong code refused")

    async with websockets.connect(URL, max_size=None) as ws:
        # 2. Right code: ready + greeting.
        await ws.send(json.dumps({"type": "hello", "code": code}))
        greeting = await collect(ws, 8)
        events = texts(greeting)
        assert events[0] == {"type": "ready"}, events[:2]
        captions = [e["text"] for e in events if e["type"] == "speech"]
        assert captions and audio_clips(greeting), events
        print(f"PASS connected, greeting: {' '.join(captions)}")

        # 3. A second visitor is refused while this one is connected.
        async with websockets.connect(URL) as other:
            await other.send(json.dumps({"type": "hello", "code": code}))
            assert json.loads(await other.recv()) == {"type": "error", "reason": "busy"}
        print("PASS second visitor refused (busy)")

        # 4. Frames: acknowledged one at a time, and produce speech.
        from ultralytics.utils import ASSETS
        frame = cv2.resize(cv2.imread(str(ASSETS / "bus.jpg")), (640, 360))
        jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])[1].tobytes()
        received, times = [], []
        for _ in range(12):  # 3 seconds at 4 frames a second, like the browser
            await asyncio.sleep(0.25)
            started = time.perf_counter()
            await ws.send(b"\x01" + jpeg)
            while True:
                message = await asyncio.wait_for(ws.recv(), timeout=10)
                received.append(message)
                if isinstance(message, str) and json.loads(message)["type"] == "frame_done":
                    break
            times.append(time.perf_counter() - started)
        received += await collect(ws, 3)
        said = [e["text"] for e in texts(received) if e["type"] == "speech"]
        print(f"  frame round trip: median {sorted(times)[len(times) // 2] * 1000:.0f} ms")
        print(f"  Theia said: {said}")
        assert any("bus" in s or "Careful" in s for s in said), "no description after frames"
        print("PASS frames processed and described")

        # 5. Push-to-talk with generated speech.
        from voice.engines import load_engine
        engine = load_engine()
        samples, rate = engine.synthesize("What's around me?", "en")
        n = int(len(samples) * 16000 / rate)
        speech = np.interp(np.linspace(0, len(samples), n, endpoint=False),
                           np.arange(len(samples)), samples)
        pcm = (np.clip(speech, -1, 1) * 32767).astype("<i2").tobytes()
        await ws.send(json.dumps({"type": "talk_start"}))
        for i in range(0, len(pcm), 3200):          # 100 ms chunks, like the browser
            await ws.send(b"\x02" + pcm[i:i + 3200])
        started = time.perf_counter()
        await ws.send(json.dumps({"type": "talk_end"}))
        answer = await collect(ws, 25)
        events = texts(answer)
        heard = [e["text"] for e in events if e["type"] == "heard"]
        replies = [e["text"] for e in events if e["type"] == "speech"]
        print(f"  heard: {heard}  ({time.perf_counter() - started:.1f} s window)")
        print(f"  reply: {replies}")
        assert heard and "around" in heard[0].lower(), heard
        assert replies, "no spoken reply"
        print("PASS push-to-talk transcribed and answered")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
    print("Web server smoke test passed.")
