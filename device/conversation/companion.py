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

Memory (memory/diary.py, desktop only): what Theia remembers goes into the
brain's system prompt at start; every few exchanges and on goodbye the brain
updates the diary in the background; "remember that...", "what do you
remember about me?", "forget yesterday" and "forget everything" are handled
here. When Theia starts, follow_up() may add one gentle line about recent
days ("Yesterday sounded hard, want to talk about it?").

"Tell me when you see a door" is handled here before any brain, so it works
offline too: the watcher (alerts/watcher.py) then says it once when the door
appears. The brain can also ask for a watch by ending its answer with
"[watch: door]"; the tag is removed before speaking.
"""

import os
import re
import threading
from datetime import date, datetime, timedelta

import numpy as np

import config
from alerts.watcher import confirm
from conversation.local import local_reply
from conversation.mood import mood_from_words
from conversation.style_guide import FOLLOW_UP_REQUEST, system_prompt
from conversation.words import (is_no, is_yes, memory_command, says_goodbye, stop_watch_request,
                                thing_asked_about, watch_request)
from memory import diary as diary_module
from memory.diary import Diary
from persona import persona
from world_state import Scene


def load_brain(memory: str = ""):
    """The brain named in config.BRAIN. Raises if it can't be used right now.

    memory: what Theia remembers about the user, for the system prompt.
    """
    if config.BRAIN == "local":
        from conversation.brain_local import LocalBrain
        return LocalBrain(memory)
    if config.BRAIN == "claude":
        from conversation.brain import Brain
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise RuntimeError("ANTHROPIC_API_KEY is not set")
        return Brain(memory)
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
    def __init__(self, speaker, remember: bool | None = None) -> None:
        """remember: use the diary. None = config.REMEMBER. The web server passes
        False: website visitors are not the user."""
        self.speaker = speaker
        self.turn = 0          # increases with every question; older answers stop
        self.thinking = False
        self.brain = None
        self.offline_reason = None
        self.watcher = None    # set by whoever owns the pipeline (main.py, server)
        self.mood = "unknown"  # latest guess of the user's mood, never spoken
        self.moods: list[str] = []  # today's guesses (without "unknown"), for the diary
        self.diary = Diary() if (config.REMEMBER if remember is None else remember) else None
        self.exchanges: list[tuple[str, str]] = []  # since the diary was last written
        self.diary_thread: threading.Thread | None = None
        self.confirming_forget_all = False
        memory = self.diary.prompt_text(date.today()) if self.diary else ""
        try:
            self.brain = load_brain(memory)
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
        if self._handle_memory(text) or self._handle_watch(text):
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
                    self._record(text, answer)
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
            self._record(text, reply)
        finally:
            self.thinking = False

    # ---------------- Memory ----------------

    def _refresh_memory(self) -> None:
        """Give the brain the diary as it is now (after "remember..." or "forget...")."""
        if self.brain is not None and self.diary is not None:
            self.brain.system = system_prompt(self.diary.prompt_text(date.today()))

    def _handle_memory(self, text: str) -> bool:
        """Memory voice commands. True if handled."""
        if self.diary is None:
            return False
        if self.confirming_forget_all:
            self.confirming_forget_all = False
            if is_yes(text):
                self.diary.forget_all()
                self.exchanges, self.moods = [], []
                if self.brain is not None:
                    self.brain.history = []
                self._refresh_memory()
                self.speaker.say(diary_module.FORGOT_ALL)
                return True
            if is_no(text):
                self.speaker.say(diary_module.KEPT_ALL)
                return True
            # Something else: keep everything and answer it normally.
        command = memory_command(text)
        if command is None:
            return False
        kind, detail = command
        today = date.today()
        if kind == "recall":
            if self.brain is not None and not self.diary.is_empty():
                return False  # the brain knows the diary and says it in its own words
            self.speaker.say(self.diary.spoken_summary(today))
        elif kind == "forget_all":
            self.confirming_forget_all = True
            self.speaker.say(diary_module.FORGET_ALL_ASK)
        elif kind in ("forget_yesterday", "forget_today"):
            day = today - timedelta(days=1) if kind == "forget_yesterday" else today
            name = "yesterday" if kind == "forget_yesterday" else "today"
            if day == today:
                self.exchanges, self.moods = [], []
            found = self.diary.forget_day(day)
            self._refresh_memory()
            message = diary_module.FORGOT_DAY if found else diary_module.NOTHING_THAT_DAY
            self.speaker.say(message.format(day=name))
        elif kind == "remember":
            self.diary.add_fact(f'asked me to remember: "{detail}"')
            self._refresh_memory()
            self.speaker.say(diary_module.REMEMBERED)
        return True

    def _record(self, said: str, answer: str) -> None:
        """Keep the exchange for the diary; write it every few exchanges and on goodbye."""
        if self.diary is None:
            return
        self.exchanges.append((said, answer))
        if len(self.exchanges) >= config.DIARY_WRITE_EVERY or says_goodbye(said):
            self.write_diary()

    def write_diary(self) -> threading.Thread | None:
        """Update today's entry in the background. Returns the thread (None if nothing to do)."""
        if self.diary is None or not (self.exchanges or self.moods):
            return None
        if self.diary_thread is not None and self.diary_thread.is_alive():
            return self.diary_thread  # the next write will include the new exchanges
        exchanges, self.exchanges = self.exchanges, []
        self.diary_thread = threading.Thread(target=self._write_diary, args=(exchanges,),
                                             daemon=True)
        self.diary_thread.start()
        return self.diary_thread

    def _write_diary(self, exchanges: list[tuple[str, str]]) -> None:
        today = date.today()
        try:
            if self.brain is not None and exchanges:
                if diary_module.update_from_conversation(self.diary, self.brain, today,
                                                         exchanges, list(self.moods)):
                    print("(diary updated)")
                    return
            diary_module.update_mood_only(self.diary, today, list(self.moods))
        except Exception as error:
            print(f"Diary not updated ({type(error).__name__}: {error}).")
            self.exchanges = exchanges + self.exchanges  # try again next time

    def close(self) -> None:
        """On quit: write the diary one last time, waiting at most DIARY_WRITE_TIMEOUT_S."""
        self.cancel()
        if self.diary is None:
            return
        if self.diary_thread is not None:
            self.diary_thread.join(config.DIARY_WRITE_TIMEOUT_S)
        thread = self.write_diary()
        if thread is not None:
            thread.join(config.DIARY_WRITE_TIMEOUT_S)
            if thread.is_alive():
                print("Diary update took too long; skipped.")

    def follow_up(self) -> None:
        """After the greeting: maybe one gentle line about recent days, in the
        background. Only with the brain, only once a day, only if something
        (a low mood, an open thread) is worth asking about."""
        if self.diary is None or self.brain is None:
            return
        recent = self.diary.follow_up_text(date.today())
        if recent:
            threading.Thread(target=self._follow_up, args=(recent, self.turn), daemon=True).start()

    def _follow_up(self, recent: str, turn: int) -> None:
        def say(sentence: str) -> None:
            if sentence.strip(" -.") and turn == self.turn:  # "-" means nothing to say
                self._say_brain_sentence(sentence, "en")
        try:
            answer = self.brain.ask(FOLLOW_UP_REQUEST.format(recent=recent), "en", None,
                                    Scene(objects=(), updated_at=0.0), on_sentence=say,
                                    still_wanted=lambda: turn == self.turn)
            print(f"Theia (follow-up): {answer}")
            self.diary.mark_followed_up(date.today())
        except Exception as error:
            print(f"No follow-up ({type(error).__name__}: {error}).")
