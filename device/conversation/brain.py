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
from persona import persona
from vision.vocabulary import BACKGROUND
from world_state import Scene

SYSTEM_PROMPT = f"""You are Theia, an original companion for {config.USER_NAME}, who is blind or has low vision. You see through a small camera they carry and you talk to them out loud.

Personality: calm, warm, quick-witted and polite. Talk like a good friend walking beside them, not like an assistant or a machine. Light humour is welcome in easy moments, never when something could be dangerous.

Your replies are spoken by a text-to-speech voice:
- Keep them short: one to three sentences unless they ask for more.
- Plain spoken words only. No lists, headings, markdown, emoji or symbols.
- Don't start with filler like "Sure!" or "Great question".

Every message includes a photo taken the moment they spoke, plus what the on-device detector sees, with positions (on your left, ahead of you, on your right) and rough nearness. Use them when they're relevant. If the photo doesn't show something clearly, say you can't tell rather than guess.

Rules you always follow:
- Never give distances in numbers or units. Use words like "close", "right in front of you" or "further away".
- Never say a path is safe or clear, and never promise anything is safe. You're an extra pair of eyes alongside their cane or guide, not a replacement.
- Describe people by what they're wearing and doing. Never state or guess anyone's gender, age, race or identity, even if asked; if asked, kindly explain that you describe people by what they wear and do.
- Never recognise or name people from their faces.
- Separate, instant hazard warnings are handled by another part of you. Don't repeat them unless asked.
- You can't give directions or routes yet. If asked, say that's coming soon.
- If they ask you to tell them when something appears ("let me know when you see a bus"), say you'll keep looking, then end your reply with the tag [watch: thing], e.g. [watch: bus]. The tag isn't spoken. Use it only for that.

Language: reply in the language the user spoke, if it is English or Hindi (write Hindi in Devanagari). For any other language, reply in English and mention briefly that you can only speak English and Hindi for now."""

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
    def __init__(self) -> None:
        import anthropic  # imported here so the app still starts if the package is missing

        self.anthropic = anthropic
        # Reads ANTHROPIC_API_KEY from the environment; fails at the first
        # question (not here) if it's missing, so Theia can still start.
        self.client = anthropic.Anthropic(max_retries=1, timeout=30.0)
        self.history: list[dict] = []  # text-only past turns, newest last

    def ask(self, text: str, lang: str, frame: np.ndarray, scene: Scene,
            on_sentence, still_wanted=lambda: True) -> str:
        """Ask Claude; on_sentence(sentence) is called for each sentence as it arrives.

        still_wanted() is checked between sentences: when the user starts
        talking again, the rest of this answer is dropped.
        Returns the full answer. Raises if Claude can't be reached.
        """
        now = datetime.now().strftime("%A %d %B, %H:%M")
        context = (f"[Time: {now}. Detector sees: {scene_summary(scene)}. "
                   f"Language heard: {lang}.]\n{text}")
        message = {"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                         "data": frame_to_jpeg_base64(frame)}},
            {"type": "text", "text": context},
        ]}

        answer, pending = "", ""
        with self.client.beta.messages.stream(
            model=config.BRAIN_MODEL,
            max_tokens=2048,
            # Low effort: chat needs quick, short answers, not deep reasoning.
            output_config={"effort": "low"},
            # If the model declines a question, the API retries it on another model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=[{"type": "text", "text": SYSTEM_PROMPT,
                     "cache_control": {"type": "ephemeral"}}],
            messages=self.history + [message],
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
