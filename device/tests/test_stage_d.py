"""
Stage D smoke test: the conversation brain.

  - what Claude is sent (photo, detector summary, cached system prompt,
    refusal fallback) and how the streamed answer is cut into sentences,
    using a fake Claude client (no internet or API key needed)
  - dropping an answer when the user starts talking again
  - refusals, and the text-only conversation memory
  - the offline fallback when there is no API key
  - a real question to Claude about a sample photo, only if
    ANTHROPIC_API_KEY is set (it costs a fraction of a cent)

Run from the device folder:
    venv\\Scripts\\python.exe -m tests.test_stage_d
"""

import base64
import os
import time
from types import SimpleNamespace

import cv2
import numpy as np

import config
from conversation.brain import Brain, frame_to_jpeg_base64, scene_summary
from conversation.companion import Companion, speaking_language
from conversation.style_guide import system_prompt
from persona import persona
from tests.test_stage_b import obj, scene

ROOM = scene(obj(1, "chair", "to your left"),
             obj(2, "person", "ahead", nearness="close", appearance="in a red top"),
             obj(3, "wall", "to your right"))
FRAME = np.zeros((720, 1280, 3), np.uint8)


class FakeStream:
    def __init__(self, chunks, stop_reason="end_turn"):
        self.text_stream = iter(chunks)
        self.final = SimpleNamespace(stop_reason=stop_reason)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get_final_message(self):
        return self.final


class FakeClient:
    """Stands in for anthropic.Anthropic(); records the request."""

    def __init__(self, chunks, stop_reason="end_turn"):
        self.requests = []
        self.chunks, self.stop_reason = chunks, stop_reason
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))

    def _stream(self, **request):
        self.requests.append(request)
        return FakeStream(self.chunks, self.stop_reason)


def fake_brain(chunks, stop_reason="end_turn") -> Brain:
    b = Brain.__new__(Brain)  # skip __init__: no real client needed
    b.client = FakeClient(chunks, stop_reason)
    b.system = system_prompt()
    b.history = []
    return b


def test_helpers() -> None:
    assert speaking_language("hi") == "hi" and speaking_language("bn") == "en"
    summary = scene_summary(ROOM)
    assert summary == ("a chair (on your left, a bit farther); "
                       "someone in a red top (ahead of you, close)"), summary
    assert scene_summary(scene()) == "nothing recognised"
    jpeg = base64.b64decode(frame_to_jpeg_base64(FRAME))
    image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    assert image.shape[1] == config.BRAIN_IMAGE_WIDTH, image.shape


def test_request_and_sentences() -> None:
    b = fake_brain(["There's someone in a red ", "top ahead of you. They seem ", "to be waving! Want me ",
                    "to keep an eye on them"])
    said = []
    answer = b.ask("Who's in front of me?", "en", FRAME, ROOM, said.append)
    assert said == ["There's someone in a red top ahead of you.", "They seem to be waving!",
                    "Want me to keep an eye on them"], said
    assert answer.startswith("There's someone")

    request = b.client.requests[0]
    assert request["model"] == "claude-opus-5-5"
    assert request["fallbacks"] == "default" and "server-side-fallback-2026-07-01" in request["betas"]
    assert request["system"][0]["cache_control"] == {"type": "ephemeral"}
    content = request["messages"][-1]["content"]
    assert content[0]["type"] == "image" and content[0]["source"]["media_type"] == "image/jpeg"
    assert "someone in a red top (ahead of you, close)" in content[1]["text"]
    assert content[1]["text"].endswith("Who's in front of me?")

    # Memory keeps text only (no old photos), and is trimmed.
    assert b.history[-2]["content"].endswith("Who's in front of me?")
    assert b.history[-1] == {"role": "assistant", "content": answer}
    for _ in range(config.BRAIN_HISTORY_TURNS + 3):
        b.ask("Again?", "en", FRAME, ROOM, lambda s: None)
    assert len(b.history) == 2 * config.BRAIN_HISTORY_TURNS
    assert all(isinstance(m["content"], str) for m in b.history)


def test_hindi_sentences() -> None:
    b = fake_brain(["आपके बाईं ओर कुर्सी है। ",
                    "सामने कोई है।"])
    said = []
    b.ask("क्या है?", "hi", FRAME, ROOM, said.append)
    assert len(said) == 2, said  # split at the Hindi full stop


def test_cancel_and_refusal() -> None:
    b = fake_brain(["One. ", "Two. ", "Three. ", "Four."])
    said = []
    b.ask("Count", "en", FRAME, ROOM, said.append, still_wanted=lambda: len(said) < 2)
    assert said == ["One.", "Two."], said        # the user spoke again: the rest is dropped

    b = fake_brain([], stop_reason="refusal")
    said = []
    assert b.ask("...", "en", FRAME, ROOM, said.append) == persona.BRAIN_DECLINED
    assert said == [persona.BRAIN_DECLINED]


class RecordingSpeaker:
    def __init__(self):
        self.said = []

    def say(self, text, lang="en"):
        self.said.append((text, lang))


def test_companion_offline() -> None:
    brain_setting = config.BRAIN
    config.BRAIN = "off"
    try:
        speaker = RecordingSpeaker()
        companion = Companion(speaker, remember=False)
        assert not companion.online and "off" in companion.offline_reason
        companion.respond("What's around me?", "en", FRAME, ROOM)
        # A new question cancels the old answer, so wait for this one first.
        for _ in range(100):
            if speaker.said:
                break
            time.sleep(0.01)
        companion.respond("", "en", FRAME, ROOM)
        for _ in range(100):
            if not companion.thinking and len(speaker.said) >= 2:
                break
            time.sleep(0.01)
        texts = [t for t, _ in speaker.said]
        assert persona.DIDNT_CATCH in texts
        assert any(t.startswith("Right now I can see a chair") for t in texts), texts
    finally:
        config.BRAIN = brain_setting


def test_claude_needs_key() -> None:
    key = os.environ.pop("ANTHROPIC_API_KEY", None)
    brain_setting = config.BRAIN
    config.BRAIN = "claude"
    try:
        companion = Companion(RecordingSpeaker(), remember=False)
        assert not companion.online and "ANTHROPIC_API_KEY" in companion.offline_reason
    finally:
        config.BRAIN = brain_setting
        if key is not None:
            os.environ["ANTHROPIC_API_KEY"] = key


def test_local_brain() -> None:
    """A real question to Gemma 3 through Ollama (free), if it's installed."""
    from conversation.brain_local import LocalBrain
    try:
        b = LocalBrain()
    except RuntimeError as error:
        print(f"  skipped: {error}")
        return
    from ultralytics.utils import ASSETS
    frame = cv2.resize(cv2.imread(str(ASSETS / "bus.jpg")), (1280, 720))
    room = scene(obj(1, "bus", "ahead"), obj(2, "person", "to your left", nearness="close",
                                               appearance="in a beige top"))
    started = time.perf_counter()
    b.warm_up()
    print(f"  model loaded in {time.perf_counter() - started:.1f} s")
    for question, lang in (("What's in front of me? And what is the person on my left wearing?", "en"),
                           ("मेरे सामने क्या है?", "hi")):
        said, first = [], []
        started = time.perf_counter()

        def on_sentence(sentence):
            if not first:
                first.append(time.perf_counter() - started)
            said.append(sentence)

        answer = b.ask(question, lang, frame, room, on_sentence)
        print(f"  [{lang}] first sentence after {first[0]:.1f} s, whole answer "
              f"{time.perf_counter() - started:.1f} s")
        print(f"  Theia: {answer}")
        assert said, answer


def test_real_claude() -> None:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("  skipped: ANTHROPIC_API_KEY is not set")
        return
    from ultralytics.utils import ASSETS
    frame = cv2.resize(cv2.imread(str(ASSETS / "bus.jpg")), (1280, 720))
    room = scene(obj(1, "bus", "ahead"), obj(2, "person", "to your left", nearness="close",
                                               appearance="in a beige top"))
    b = Brain()
    said, first = [], []
    started = time.perf_counter()

    def on_sentence(sentence):
        if not first:
            first.append(time.perf_counter() - started)
        said.append(sentence)

    answer = b.ask("What's in front of me? And what is the person on my left wearing?",
                   "en", frame, room, on_sentence)
    print(f"  first sentence after {first[0]:.1f} s, whole answer {time.perf_counter() - started:.1f} s")
    print(f"  Theia: {answer}")
    assert said and not any(ch.isdigit() for ch in answer), answer
    for word in ("man", "woman", "male", "female", "guy", "lady"):
        assert f" {word} " not in f" {answer.lower()} ", answer


if __name__ == "__main__":
    for test in (test_helpers, test_request_and_sentences, test_hindi_sentences,
                 test_cancel_and_refusal, test_companion_offline, test_claude_needs_key,
                 test_local_brain, test_real_claude):
        test()
        print(f"PASS {test.__name__}")
    print("Stage D smoke test passed.")
