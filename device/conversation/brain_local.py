"""
brain_local.py - Theia's free brain: a small AI model on this laptop.

Runs Gemma 3 (4B) through Ollama, a free program that runs AI models
locally. Gemma 3 can look at images, so it sees the same photo the Claude
brain would, and it speaks many languages including Hindi. Nothing leaves
the laptop and there are no limits or costs. It is less clever than Claude.

It uses the same persona, rules and helpers as the Claude brain (brain.py),
and the same interface: ask() streams the answer sentence by sentence.

Needs Ollama running with the model downloaded:
    ollama pull gemma3:4b
"""

from datetime import datetime

import numpy as np

import config
from conversation.brain import SENTENCE_END, SYSTEM_PROMPT, frame_to_jpeg_base64, scene_summary
from world_state import Scene


class LocalBrain:
    name = "local"

    def __init__(self) -> None:
        import ollama  # imported here so the app still starts if the package is missing

        self.client = ollama.Client(host=config.OLLAMA_HOST, timeout=60)
        # Fail now (and fall back to offline answers) if Ollama isn't running
        # or the model hasn't been downloaded.
        try:
            self.client.show(config.LOCAL_MODEL)
        except ollama.ResponseError:
            raise RuntimeError(f"model {config.LOCAL_MODEL} not downloaded "
                               f"(run: ollama pull {config.LOCAL_MODEL})")
        except Exception:
            raise RuntimeError("Ollama is not running (install it from ollama.com and start it)")
        self.history: list[dict] = []

    def warm_up(self) -> None:
        """Load the model into memory now, so the first question isn't slow."""
        self.client.chat(model=config.LOCAL_MODEL, messages=[{"role": "user", "content": "Hi"}],
                         options={"num_predict": 1}, keep_alive=config.LOCAL_KEEP_ALIVE)

    def ask(self, text: str, lang: str, frame: np.ndarray, scene: Scene,
            on_sentence, still_wanted=lambda: True) -> str:
        """Same as Brain.ask(): on_sentence(sentence) for each sentence as it arrives."""
        now = datetime.now().strftime("%A %d %B, %H:%M")
        context = (f"[Time: {now}. Detector sees: {scene_summary(scene)}. "
                   f"Language heard: {lang}.]\n{text}")
        message = {"role": "user", "content": context}
        if config.LOCAL_SEND_IMAGE:
            message["images"] = [frame_to_jpeg_base64(frame)]

        answer, pending = "", ""
        stream = self.client.chat(
            model=config.LOCAL_MODEL,
            messages=[{"role": "system", "content": SYSTEM_PROMPT}] + self.history + [message],
            stream=True,
            # Short spoken answers; keep the model loaded between questions.
            options={"num_predict": 200, "temperature": 0.7},
            keep_alive=config.LOCAL_KEEP_ALIVE,
        )
        for chunk in stream:
            piece = chunk.message.content or ""
            answer += piece
            pending += piece
            *done, pending = SENTENCE_END.split(pending)
            for sentence in done:
                if not still_wanted():
                    return answer
                on_sentence(sentence.strip())
        if pending.strip() and still_wanted():
            on_sentence(pending.strip())

        # Text-only memory, like the Claude brain.
        self.history += [{"role": "user", "content": context},
                         {"role": "assistant", "content": answer}]
        self.history = self.history[-2 * config.BRAIN_HISTORY_TURNS:]
        return answer
