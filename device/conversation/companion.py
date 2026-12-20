"""
companion.py - From "the user said something" to Theia's spoken reply.

Uses the brain chosen in config.BRAIN when it can: "local" (Gemma 3 on this
laptop, free) or "claude" (online, paid). When that brain isn't available
(Ollama not running, no API key, no internet) it falls back to the offline
keyword answers. The answer is worked out on a
background thread, so the camera and the hazard warnings never wait for it.

If the user starts talking again while Theia is still answering, the rest of
the old answer is dropped (cancel()).

After each answer Theia quietly guesses the user's mood (conversation/mood.py)
on another thread, so the spoken answer is never delayed. The latest guess is
kept in self.mood, and today's guesses in self.moods, for the diary.

"Tell me when you see a door" is handled here before any brain, so it works
offline too: the watcher (alerts/watcher.py) then says it once when the door
appears. The brain can also ask for a watch by ending its answer with
"[watch: door]"; the tag is removed before speaking.
"""

import os
import re
import threading
from datetime import datetime

import numpy as np

import config
from alerts.watcher import confirm
from conversation.local import local_reply
from conversation.mood import mood_from_words
from conversation.words import stop_watch_request, thing_asked_about, watch_request
from persona import persona
from world_state import Scene


def load_brain():
    """The brain named in config.BRAIN. Raises if it can't be used right now."""
    if config.BRAIN == "local":
        from conversation.brain_local import LocalBrain
        return LocalBrain()
    if config.BRAIN == "claude":
        from conversation.brain import Brain
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise RuntimeError("ANTHROPIC_API_KEY is not set")
        return Brain()
    raise RuntimeError("BRAIN is set to 'off' in config.py")


# "[watch: bus]" at the end of a brain answer.
WATCH_TAG = re.compile(r"\[\s*watch\s*:\s*([^\]]*)\]", re.IGNORECASE)


def split_watch_tag(sentence: str) -> tuple[str, str | None]:
    """("I'll keep an eye out.", "bus") from "I'll keep an eye out. [watch: bus]".

    The thing must be in Theia's vocabulary (or a synonym), otherwise it is ignored.
    """
    match = WATCH_TAG.search(sentence)
    if not match:
        return sentence, None
    return WATCH_TAG.sub("", sentence).strip(), thing_asked_about(match.group(1))


def speaking_language(lang: str) -> str:
    """Theia can only speak the languages it has voices for; English otherwise."""
    return lang if lang in config.VOICES else "en"


class Companion:
    def __init__(self, speaker) -> None:
        self.speaker = speaker
        self.turn = 0          # increases with every question; older answers stop
        self.thinking = False
        self.brain = None
        self.offline_reason = None
        self.watcher = None    # set by whoever owns the pipeline (main.py, server)
        self.mood = "unknown"  # latest guess of the user's mood, never spoken
        self.moods: list[str] = []  # today's guesses (without "unknown"), for the diary
        try:
            self.brain = load_brain()
        except Exception as error:
            self.offline_reason = str(error)

    @property
    def online(self) -> bool:
        return self.brain is not None

    def cancel(self) -> None:
        """The user started talking: stop the current answer."""
        self.turn += 1

    def respond(self, text: str, lang: str, frame: np.ndarray, scene: Scene) -> None:
        """Answer in the background. text == "" means nothing was understood."""
        self.turn += 1
        if not text:
            self.speaker.say(persona.DIDNT_CATCH)
            return
        if self._handle_watch(text):
            return
        threading.Thread(target=self._answer, daemon=True,
                         args=(self.turn, text, lang, frame.copy(), scene)).start()

    def _guess_mood(self, text: str) -> None:
        """Ask the brain for the mood after the answer; keywords if that fails."""
        try:
            mood = self.brain.guess_mood()
        except Exception as error:
            print(f"Mood guess failed ({type(error).__name__}); using keywords.")
            mood = mood_from_words(text)
        self._note_mood(mood)

    def _note_mood(self, mood: str) -> None:
        self.mood = mood
        if mood != "unknown":
            self.moods.append(mood)
            print(f"(mood: {mood})")

    def _handle_watch(self, text: str) -> bool:
        """"Tell me when you see X" / "stop looking". True if handled."""
        if self.watcher is None:
            return False
        if stop_watch_request(text) and self.watcher.watching:
            self.watcher.stop()
            self.speaker.say("Okay, I've stopped looking.")
            return True
        label = watch_request(text)
        if label is None:
            return False
        self.watcher.watch(label)
        reply = confirm(label)
        print(f"Theia: {reply} (watching for {label})")
        self.speaker.say(reply)
        return True

    def _say_brain_sentence(self, sentence: str, lang: str) -> None:
        """Speak one sentence from the brain, taking out a watch request."""
        sentence, label = split_watch_tag(sentence)
        if label and self.watcher is not None:
            self.watcher.watch(label)
            print(f"(watching for {label})")
        if sentence:
            self.speaker.say(sentence, lang)

    def _answer(self, turn: int, text: str, lang: str, frame, scene: Scene) -> None:
        voice_lang = speaking_language(lang)
        self.thinking = True
        try:
            if self.brain is not None:
                try:
                    answer = self.brain.ask(
                        text, lang, frame, scene,
                        on_sentence=lambda s: self._say_brain_sentence(s, voice_lang),
                        still_wanted=lambda: turn == self.turn)
                    print(f"Theia: {answer}")
                    if turn == self.turn:  # not cut short by a new question
                        threading.Thread(target=self._guess_mood, args=(text,),
                                         daemon=True).start()
                    return
                except Exception as error:
                    print(f"Online brain unavailable ({type(error).__name__}: {error}); "
                          "answering offline.")
                    if turn == self.turn:
                        self.speaker.say(persona.BRAIN_UNREACHABLE)
            # Offline: simple answers in English.
            reply = local_reply(text, scene, datetime.now()) or persona.heard_only(text)
            self._note_mood(mood_from_words(text))
            if turn == self.turn:
                print(f"Theia: {reply}")
                self.speaker.say(reply)
        finally:
            self.thinking = False
