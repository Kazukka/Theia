"""
brain_local.py - Theia's free brain: a small AI model on this laptop.

Runs Gemma 3 (4B) through Ollama, a free program that runs AI models
locally. Gemma 3 can look at images, so it sees the same photo the Claude
brain would, and it speaks many languages including Hindi. Nothing leaves
the laptop and there are no limits or costs. It is less clever than Claude.

It uses the same style guide, examples and helpers as the Claude brain
(brain.py), and the same interface: ask() streams the answer sentence by
sentence.

Ollama silently cuts a prompt longer than its context window (2048 tokens by
default), which would lose the style guide. num_ctx = config.LOCAL_CONTEXT
makes the window big enough; the number of prompt tokens Ollama actually
read is printed after each answer (prompt_eval_count) so this can be checked.

Needs Ollama running with the model downloaded:
    ollama pull gemma3:4b
"""

from datetime import datetime

import numpy as np

import config
from conversation.brain import SENTENCE_END, frame_to_jpeg_base64, scene_summary
from conversation.examples import example_turns
from conversation.mood import MOOD_REQUEST, parse_mood
from conversation.style_guide import context_message, system_prompt
from world_state import Scene


class LocalBrain:
    name = "local"

    def __init__(self, memory: str = "") -> None:
        import ollama  # imported here so the app still starts if the package is missing

        self.client = ollama.Client(host=config.OLLAMA_HOST, timeout=config.LOCAL_TIMEOUT_S)
        # Fail now (and fall back to offline answers) if Ollama isn't running
        # or the model hasn't been downloaded.
        try:
            self.client.show(config.LOCAL_MODEL)
        except ollama.ResponseError:
            raise RuntimeError(f"model {config.LOCAL_MODEL} not downloaded "
                               f"(run: ollama pull {config.LOCAL_MODEL})")
        except Exception:
            raise RuntimeError("Ollama is not running (install it from ollama.com and start it)")
        self.system = system_prompt(memory)  # style guide + what Theia remembers
        self.history: list[dict] = []
        self.last_prompt_tokens = 0    # what Ollama read last time (prompt_eval_count)

    def messages(self, message: dict) -> list[dict]:
        """Style guide, examples, recent conversation, then the new message."""
        return ([{"role": "system", "content": self.system}] + example_turns()
                + self.history + [message])

    def warm_up(self) -> None:
        """Load the model and read the style guide and examples now, so the
        first question isn't slow (Ollama reuses what it has already read)."""
        self.client.chat(model=config.LOCAL_MODEL,
                         messages=self.messages({"role": "user", "content": "(warming up)"}),
                         options={"num_predict": 1, "num_ctx": config.LOCAL_CONTEXT},
                         keep_alive=config.LOCAL_KEEP_ALIVE)

    def ask(self, text: str, lang: str, frame: np.ndarray, scene: Scene,
            on_sentence, still_wanted=lambda: True) -> str:
        """Same as Brain.ask(): on_sentence(sentence) for each sentence as it arrives."""
        now = datetime.now().strftime("%A %d %B, %H:%M")
        context = context_message(text, lang, now, scene_summary(scene))
        message = {"role": "user", "content": context}
        if config.LOCAL_SEND_IMAGE and frame is not None:
            message["images"] = [frame_to_jpeg_base64(frame)]

        answer, pending = "", ""
        stream = self.client.chat(
            model=config.LOCAL_MODEL,
            messages=self.messages(message),
            stream=True,
            # Short spoken answers; a context window big enough for the whole
            # prompt; keep the model loaded between questions.
            options={"num_predict": 200, "temperature": 0.7, "num_ctx": config.LOCAL_CONTEXT},
            keep_alive=config.LOCAL_KEEP_ALIVE,
        )
        for chunk in stream:
            if chunk.done and chunk.prompt_eval_count:
                self.last_prompt_tokens = chunk.prompt_eval_count
                print(f"(local brain read {chunk.prompt_eval_count} prompt tokens "
                      f"of a {config.LOCAL_CONTEXT}-token window)")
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

    def guess_mood(self) -> str:
        """The user's mood from their last message (never spoken).

        Asked as one more message in the same conversation, so Ollama reuses
        the guide, examples and history it has already read: only a few new
        tokens, and the next question doesn't have to re-read anything.
        """
        if not self.history:
            return "unknown"
        messages = ([{"role": "system", "content": self.system}] + example_turns()
                    + list(self.history) + [{"role": "user", "content": MOOD_REQUEST}])
        response = self.client.chat(model=config.LOCAL_MODEL, messages=messages, format="json",
                                    options={"num_predict": 20, "temperature": 0,
                                             "num_ctx": config.LOCAL_CONTEXT},
                                    keep_alive=config.LOCAL_KEEP_ALIVE)
        return parse_mood(response.message.content)

    def json_task(self, instructions: str, content: str, max_tokens: int = 600) -> str:
        """A one-off job that answers in JSON (used by the diary). Returns the raw text."""
        response = self.client.chat(
            model=config.LOCAL_MODEL,
            messages=[{"role": "system", "content": instructions},
                      {"role": "user", "content": content}],
            format="json",
            options={"num_predict": max_tokens, "temperature": 0.2,
                     "num_ctx": config.LOCAL_CONTEXT},  # same window: no model reload
            keep_alive=config.LOCAL_KEEP_ALIVE)
        return response.message.content
