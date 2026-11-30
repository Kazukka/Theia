"""
app.py - Theia's web server: the website's /live page talks to it.

The browser opens a WebSocket to /ws and they exchange:

  browser -> server
    {"type": "hello", "code": "..."}   first message: the secret access code
    binary 0x01 + JPEG                 a camera frame (only after "frame_done")
    {"type": "talk_start"}             the talk button went down
    binary 0x02 + 16 kHz 16-bit PCM    microphone audio while it is held
    {"type": "talk_end"}               the talk button came up

  server -> browser
    {"type": "ready"} or {"type": "error", "reason": ...}
    {"type": "frame_done"}             ready for the next frame (so frames never queue up)
    {"type": "speech", "text": ...}    caption, followed by:
    binary 0x03 + WAV                  the speech audio to play
    {"type": "stop"}                   stop playing now (a warning is coming)
    {"type": "heard", "text": ...}     what Whisper understood
    {"type": "ping"}                   every 2 s, so the page notices a dead connection

Security: the access code comes from the THEIA_ACCESS_CODE environment
variable and must match exactly; only one visitor at a time; frames and
audio are never saved.
"""

import asyncio
import hmac
import json
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect

import config
from core.pipeline import Models
from listening.transcriber import Transcriber
from persona import persona
from server.session import Session, now_text
from voice.engines import load_engine
from voice.speaker import Speaker

FRAME = 0x01
AUDIO = 0x02


class Shared:
    """Everything loaded once when the server starts and shared by visitors."""

    def __init__(self) -> None:
        print("Loading the voice...")
        self.engine = load_engine()
        print(f"Voice: {self.engine.name}")
        loader = Speaker(self.engine)  # only used to load the warning cache
        loader.prepare(persona.fixed_phrases())
        self.warnings = loader.cache
        print("Loading speech recognition...")
        self.transcriber = Transcriber()
        print(f"Listening with Whisper {self.transcriber.model_name} on {self.transcriber.device}")
        self.models = Models()
        self.busy = False  # True while a visitor is connected


shared: Shared | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global shared
    shared = await asyncio.to_thread(Shared)
    print(f"Theia is ready on port {config.SERVER_PORT}.")
    yield


app = FastAPI(lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    """For checking the server and tunnel from a browser."""
    return {"ok": shared is not None, "busy": bool(shared and shared.busy)}


def code_is_right(given: str) -> bool:
    expected = os.environ.get("THEIA_ACCESS_CODE", "")
    # compare_digest takes the same time however much matches, so the code
    # can't be guessed letter by letter from response times.
    return bool(expected) and hmac.compare_digest(given.encode(), expected.encode())


@app.websocket("/ws")
async def live(ws: WebSocket) -> None:
    await ws.accept()

    # --- The first message must be the right access code ---
    try:
        hello = json.loads(await asyncio.wait_for(ws.receive_text(), timeout=10))
    except Exception:
        await ws.close(code=1008)
        return
    if hello.get("type") != "hello" or not code_is_right(str(hello.get("code", ""))):
        await ws.send_text(json.dumps({"type": "error", "reason": "wrong_code"}))
        await ws.close(code=1008)
        return
    if shared is None or shared.busy:
        await ws.send_text(json.dumps({"type": "error", "reason": "busy"}))
        await ws.close(code=1013)
        return
    shared.busy = True
    print(f"[{now_text()}] Visitor connected.")

    # --- Outgoing messages: worker threads hand them to the event loop ---
    loop = asyncio.get_running_loop()
    outbox: asyncio.Queue = asyncio.Queue()

    def send(message) -> None:
        loop.call_soon_threadsafe(outbox.put_nowait, message)

    async def sender() -> None:
        while True:
            message = await outbox.get()
            if isinstance(message, bytes):
                await ws.send_bytes(message)
            else:
                await ws.send_text(message)

    async def heartbeat() -> None:
        while True:
            await asyncio.sleep(2)
            send(json.dumps({"type": "ping"}))

    session = await asyncio.to_thread(Session, shared, send)
    tasks = [asyncio.create_task(sender()), asyncio.create_task(heartbeat())]
    send(json.dumps({"type": "ready"}))
    session.greet()

    started = time.monotonic()
    try:
        while True:
            message = await ws.receive()
            if message["type"] == "websocket.disconnect":
                break
            data = message.get("bytes")
            if data:
                if data[0] == FRAME:
                    # The browser sends the next frame only after "frame_done",
                    # so frames never pile up: old ones are dropped in the browser.
                    await asyncio.to_thread(session.process_frame, data[1:])
                    send(json.dumps({"type": "frame_done"}))
                elif data[0] == AUDIO:
                    session.add_audio(data[1:])
                continue
            event = json.loads(message.get("text") or "{}").get("type")
            if event == "talk_start":
                session.talk_start()
            elif event == "talk_end":
                asyncio.create_task(asyncio.to_thread(session.talk_end))
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        for task in tasks:
            task.cancel()
        session.close()
        shared.busy = False
        print(f"[{now_text()}] Visitor left after {time.monotonic() - started:.0f} s.")
