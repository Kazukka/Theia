"""
brain.py - Theia's online brain: Claude, with the camera image.

When the user asks something, Claude gets the photo taken at that moment,
the detector's list of what is where, the time, and the recent conversation,
and answers as Theia. The answer is streamed: each sentence is handed to the
voice as soon as it is complete, so Theia starts talking before the whole
answer has arrived.

Hazard warnings never come from here. They stay instant and local
(alerts/announcer.py); this is only for conversation.

Needs ANTHROPIC_API_KEY set in the environment. Without it, or without the
internet, Theia falls back to its offline answers (conversation/local.py).
Photos and speech are sent to Anthropic only when the user asks a question,
and are never saved on this computer.
"""

import base64
import re
from datetime import datetime

import cv2
import numpy as np

import config
from conversation.examples import example_turns
from conversation.mood import MOOD_REQUEST, parse_mood
from conversation.style_guide import context_message, system_prompt
from persona import persona
from vision.vocabulary import BACKGROUND
from world_state import Scene

# How Theia talks (the system prompt) lives in style_guide.py, and the
# example conversations in examples.py; both brains share them.

# Sentence ends: . ! ? and the Hindi full stop (danda).
SENTENCE_END = re.compile(r"(?<=[.!?।])\s+")


def frame_to_jpeg_base64(frame: np.ndarray) -> str:
    """Shrink the photo (fewer tokens, faster upload) and encode it as JPEG."""
    height, width = frame.shape[:2]
    scale = config.BRAIN_IMAGE_WIDTH / width
    if scale < 1:
        frame = cv2.resize(frame, (config.BRAIN_IMAGE_WIDTH, int(height * scale)),
                           interpolation=cv2.INTER_AREA)
    ok, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
    return base64.standard_b64encode(jpeg.tobytes()).decode("ascii")


def scene_summary(scene: Scene) -> str:
    """The detector's view in plain words, e.g. "a chair (on your left, a bit farther)"."""
    parts = []
    for o in scene.objects:
        if o.label in BACKGROUND:
            continue
        thing = persona.noun(o.label) + (f" {o.appearance}" if o.appearance else "")
        state = f"{persona.PLACES[o.position]}, {o.nearness}"
        if o.approaching:
            state += ", coming closer"
        parts.append(f"{thing} ({state})")
    return "; ".join(parts) if parts else "nothing recognised"


class Brain:
    def __init__(self, memory: str = "") -> None:
        import anthropic  # imported here so the app still starts if the package is missing

        self.anthropic = anthropic
        # Reads ANTHROPIC_API_KEY from the environment; fails at the first
        # question (not here) if it's missing, so Theia can still start.
        self.client = anthropic.Anthropic(max_retries=1, timeout=30.0)
        self.system = system_prompt(memory)  # style guide + what Theia remembers
        self.history: list[dict] = []  # text-only past turns, newest last

    def ask(self, text: str, lang: str, frame: np.ndarray, scene: Scene,
            on_sentence, still_wanted=lambda: True) -> str:
        """Ask Claude; on_sentence(sentence) is called for each sentence as it arrives.

        still_wanted() is checked between sentences: when the user starts
        talking again, the rest of this answer is dropped.
        Returns the full answer. Raises if Claude can't be reached.
        """
        now = datetime.now().strftime("%A %d %B, %H:%M")
        context = context_message(text, lang, now, scene_summary(scene))
        content = [{"type": "text", "text": context}]
        if frame is not None:  # no photo for the morning follow-up
            content.insert(0, {"type": "image", "source": {
                "type": "base64", "media_type": "image/jpeg", "data": frame_to_jpeg_base64(frame)}})
        message = {"role": "user", "content": content}

        answer, pending = "", ""
        with self.client.beta.messages.stream(
            model=config.BRAIN_MODEL,
            max_tokens=2048,
            # Low effort: chat needs quick, short answers, not deep reasoning.
            output_config={"effort": "low"},
            # If the model declines a question, the API retries it on another model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=[{"type": "text", "text": self.system,
                     "cache_control": {"type": "ephemeral"}}],
            messages=example_turns() + self.history + [message],
        ) as stream:
            for chunk in stream.text_stream:
                answer += chunk
                pending += chunk
                *done, pending = SENTENCE_END.split(pending)
                for sentence in done:
                    if not still_wanted():
                        return answer
                    on_sentence(sentence.strip())
            final = stream.get_final_message()

        if final.stop_reason == "refusal":
            answer = pending = persona.BRAIN_DECLINED
        if pending.strip() and still_wanted():
            on_sentence(pending.strip())

        # Keep the conversation as text only: photos of earlier moments
        # would cost a lot and say little about the present.
        self.history += [{"role": "user", "content": context},
                         {"role": "assistant", "content": answer}]
        self.history = self.history[-2 * config.BRAIN_HISTORY_TURNS:]
        return answer

    def _small_request(self, system, messages: list[dict], max_tokens: int) -> str:
        """A short, non-streamed request; returns the text ("" if declined)."""
        response = self.client.beta.messages.create(
            model=config.BRAIN_MODEL,
            max_tokens=max_tokens,
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=system,
            messages=messages,
        )
        if response.stop_reason == "refusal":
            return ""
        return "".join(block.text for block in response.content if block.type == "text")

    def guess_mood(self) -> str:
        """The user's mood from their last message (never spoken). Same
        conversation as the answer, so the cached prompt is reused."""
        if not self.history:
            return "unknown"
        system = [{"type": "text", "text": self.system, "cache_control": {"type": "ephemeral"}}]
        messages = example_turns() + list(self.history) + [{"role": "user", "content": MOOD_REQUEST}]
        return parse_mood(self._small_request(system, messages, max_tokens=1024))

    def json_task(self, instructions: str, content: str, max_tokens: int = 4096) -> str:
        """A one-off job that answers in JSON (used by the diary). Returns the raw text."""
        return self._small_request(instructions, [{"role": "user", "content": content}],
                                   max_tokens=max_tokens)
