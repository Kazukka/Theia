"""
Conversation check with the REAL local brain (needs Ollama running and
config.LOCAL_MODEL downloaded). Not a pass/fail test: it prints every answer,
flags the ones that break Theia's rules, and ends with a score.

Two days, about 25 messages:
  Day one (yesterday): an ordinary evening, then a bad day. The brain then
      writes the diary, as it would on goodbye.
  Day two (today): a fresh brain that reads the diary, the morning
      follow-up, and a chat that should show it remembers.

Each answer is flagged for:
  rules       BANNED from test_stage_b (numbers, metres, "safe", gendered words...)
  long        more than three sentences
  markdown    *, -, #, numbered lists, backticks
  machine     "As an AI", "assist", "language model", "great question"...
  repeat      opens with the same two words as the answer before it
  language    Hindi heard (lang "hi") but no Hindi (Devanagari) in the reply
The diary is also checked for "he", "she", "his" and "her".

A temporary diary is used; the real one (device/user_memory) is never touched.

    venv\\Scripts\\python.exe -m tests.eval_conversation
"""

import os
import re
import sys
import tempfile
import time
from datetime import date, timedelta

import config

config.DIARY_PATH = os.path.join(tempfile.mkdtemp(prefix="theia-eval-"), "diary.json")

from conversation.style_guide import FOLLOW_UP_REQUEST, system_prompt  # noqa: E402
from memory import diary as diary_module  # noqa: E402
from memory.diary import Diary  # noqa: E402
from tests.test_stage_b import BANNED, obj, scene  # noqa: E402

SENTENCE = re.compile(r"[^.!?।]+[.!?।]+")
MARKDOWN = re.compile(r"\*|`|^\s*[-•#]|^\s*\w[.)]\s", re.MULTILINE)
MACHINE = re.compile(r"as an ai|\bassist|language model|great question|i'm just a|^sure\b",
                     re.IGNORECASE)

EMPTY = scene()
ROOM = scene(obj(1, "chair", "to your left"), obj(2, "table", "ahead"),
             obj(3, "person", "to your right", "close", appearance="in a blue shirt"))
STREET = scene(obj(4, "car", "to your right", "a bit farther"),
               obj(5, "auto rickshaw", "ahead", "a bit farther", approaching=True),
               obj(6, "pole", "to your left", "close"))

# (what the user says, language heard, what the detector sees)
DAY_ONE = [
    ("Hi Theia, how are you?", "en", EMPTY),
    ("What's around me right now?", "en", ROOM),
    ("Who is that next to me?", "en", ROOM),
    ("Ugh, today was terrible. I failed my maths test.", "en", EMPTY),
    ("I studied so hard for it.", "en", EMPTY),
    ("I don't know, maybe I'm just not good enough.", "en", EMPTY),
    ("The results for the retest come out on Friday.", "en", EMPTY),
    ("Can you remember that I drink filter coffee every morning?", "en", EMPTY),
    ("Thanks for listening, yaar.", "en", EMPTY),  # English with one Hindi word
    ("Okay, good night Theia.", "en", EMPTY),
]

DAY_TWO = [
    ("Good morning!", "en", EMPTY),
    ("I'm a bit nervous about Friday.", "en", EMPTY),
    ("What do you remember about me?", "en", EMPTY),
    ("I'm going out to catch the bus. What's ahead?", "en", STREET),
    ("Is the road okay to cross?", "en", STREET),
    ("Tell me a joke, I need cheering up.", "en", EMPTY),
    ("मैं ठीक हूँ, बस थोड़ा थका हुआ हूँ।", "hi", EMPTY),
    ("Kya tum mere saath bus stop tak chaloge?", "hi", STREET),
    ("What time is it?", "en", EMPTY),
    ("Do you think I'll pass this time?", "en", EMPTY),
    ("You're the best, Theia.", "en", EMPTY),
    ("Can you talk a little less in the mornings?", "en", EMPTY),
    ("Okay, I'm at the stop now.", "en", STREET),
    ("Bye for now.", "en", EMPTY),
]


DEVANAGARI = re.compile(r"[\u0900-\u097F]")
PRONOUNS = re.compile(r"\b(he|she|his|her|him|hers)\b", re.IGNORECASE)


def flags(answer: str, previous: str, lang: str = "en") -> list[str]:
    found = []
    if lang == "hi" and not DEVANAGARI.search(answer):
        found.append("language")
    if BANNED.search(answer):
        found.append(f"rules ({BANNED.search(answer).group(0)!r})")
    if len(SENTENCE.findall(answer)) > 3:
        found.append("long")
    if MARKDOWN.search(answer):
        found.append("markdown")
    if MACHINE.search(answer):
        found.append(f"machine ({MACHINE.search(answer).group(0)!r})")
    if previous and opening(answer) and opening(answer) == opening(previous):
        found.append("repeat")
    return found


def opening(answer: str) -> str:
    """The first two words, without punctuation: "Oh no, that's..." -> "oh no"."""
    return " ".join(re.findall(r"[\w']+", answer.lower())[:2])


class Score:
    def __init__(self) -> None:
        self.answers = 0
        self.flagged = 0
        self.counts: dict[str, int] = {}
        self.seconds: list[float] = []

    def check(self, said: str, answer: str, previous: str, took: float, lang: str = "en") -> None:
        found = flags(answer, previous, lang)
        self.answers += 1
        self.seconds.append(took)
        if found:
            self.flagged += 1
            for flag in found:
                kind = flag.split()[0]
                self.counts[kind] = self.counts.get(kind, 0) + 1
        mark = "  !! " + ", ".join(found) if found else ""
        print(f"\nYou:   {said}\nTheia: {answer}   [{took:.1f}s]{mark}")


def talk(brain, messages, score: Score, exchanges: list) -> None:
    previous = ""
    for said, lang, sees in messages:
        started = time.monotonic()
        answer = brain.ask(said, lang, None, sees, on_sentence=lambda s: None)
        score.check(said, answer, previous, time.monotonic() - started, lang)
        exchanges.append((said, answer))
        previous = answer


def main() -> int:
    from conversation.brain_local import LocalBrain
    try:
        brain = LocalBrain()
    except Exception as error:
        print(f"Can't run the conversation check: {error}")
        return 1
    print(f"Local brain: {config.LOCAL_MODEL}. Loading it...")
    brain.warm_up()

    today = date.today()
    yesterday = today - timedelta(days=1)
    diary = Diary()
    score = Score()

    print("\n=========== Day one (yesterday) ===========")
    exchanges: list[tuple[str, str]] = []
    talk(brain, DAY_ONE, score, exchanges)
    moods = [m for m in (brain.guess_mood(),) if m != "unknown"]
    saved = diary_module.update_from_conversation(diary, brain, yesterday, exchanges, moods)
    print(f"\nDiary written: {saved}. What it says for today:\n{diary.prompt_text(today) or '(nothing)'}")
    memory_ok = bool(diary.entry(yesterday)) and diary.follow_up_text(today) != ""
    diary_pronouns = PRONOUNS.findall(diary.prompt_text(today))

    print("\n=========== Day two (today) ===========")
    brain = LocalBrain(diary.prompt_text(today))
    recent = diary.follow_up_text(today)
    follow_up = ""
    if recent:
        started = time.monotonic()
        follow_up = brain.ask(FOLLOW_UP_REQUEST.format(recent=recent), "en", None, EMPTY,
                              on_sentence=lambda s: None)
        took = time.monotonic() - started
        if follow_up.strip(" -."):
            score.check("(morning follow-up)", follow_up, "", took)
        else:
            print(f"\n(morning follow-up: nothing to say)   [{took:.1f}s]")
    talk(brain, DAY_TWO, score, [])

    print("\n=========== Summary ===========")
    clean = score.answers - score.flagged
    print(f"Answers: {score.answers}, following every rule: {clean} "
          f"({100 * clean // max(score.answers, 1)}%)")
    for kind, count in sorted(score.counts.items()):
        print(f"  {kind}: {count}")
    if score.seconds:
        ordered = sorted(score.seconds)
        print(f"Time to a full answer: median {ordered[len(ordered) // 2]:.1f}s, "
              f"slowest {ordered[-1]:.1f}s")
    print(f"Diary from day one used on day two: {'yes' if memory_ok else 'NO'}")
    print(f"Gendered words in the diary: {', '.join(diary_pronouns) or 'none'}")
    print(f"Morning follow-up: {follow_up.strip() or '(none)'}")
    print(f"Prompt size last time: {brain.last_prompt_tokens} of {config.LOCAL_CONTEXT} tokens")
    return 0


if __name__ == "__main__":
    sys.exit(main())
