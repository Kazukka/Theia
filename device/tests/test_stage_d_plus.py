"""
Stage D+ smoke test: Theia as a friend.

Phase 1, quiet by default:
  - a busy room produces no speech; hazards still warn at once
  - "tell me when you see X" is said once, then Theia stops watching
  - "is there a chair?", "anything near me?", "what's on my left?" offline
Phase 2, how Theia talks:
  - every example reply follows the wording rules, in at most three sentences
  - both brains send the same style guide and examples; num_ctx is set
  - the whole prompt stays within the token budget (printed)
Phase 3, the user's mood:
  - guessed after the answer, never spoken, never delaying the answer
Phase 4, the diary:
  - write, read, prune, forget; never used in server mode
  - the morning follow-up only when there's something to follow up
  - quitting never waits longer than DIARY_WRITE_TIMEOUT_S

The tests point config.DIARY_PATH at a temporary folder, so the real diary
is never touched.

No models, camera or microphone needed.

Run from the device folder:
    venv\\Scripts\\python.exe -m tests.test_stage_d_plus
"""

import inspect
import json
import os
import random
import re
import tempfile
import time
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import numpy as np

import config
from alerts.announcer import Announcer
from alerts.watcher import Watcher
from conversation import examples, style_guide
from conversation.brain import Brain
from conversation.brain_local import LocalBrain
from conversation.companion import Companion, split_watch_tag
from conversation.local import local_reply
from conversation.mood import MOOD_REQUEST, mood_from_words, parse_mood
from conversation.words import (memory_command, stop_watch_request, thing_asked_about,
                                 watch_request)
from memory import diary as diary_module
from memory.diary import Diary
from server.session import Session
from tests.test_stage_b import BANNED, obj, scene

# Never touch the real diary.
TEMP = tempfile.mkdtemp(prefix="theia-test-")
config.DIARY_PATH = os.path.join(TEMP, "diary.json")

FRAME = np.zeros((10, 10, 3), np.uint8)
NOW = datetime(2026, 12, 20, 18, 0)


class FakeSpeaker:
    """Records what would be said."""

    def __init__(self) -> None:
        self.said: list[str] = []

    def say(self, text: str, lang: str = "en") -> None:
        self.said.append(text)

    def alert(self, text: str, lang: str = "en") -> None:
        self.said.append(text)


def offline_companion() -> tuple[Companion, FakeSpeaker, Watcher]:
    speaker = FakeSpeaker()
    companion = Companion(speaker, remember=False)
    companion.brain = None  # offline answers, whatever is installed
    companion.watcher = Watcher()
    return companion, speaker, companion.watcher


# ---------------- Quiet by default ----------------

def test_quiet_is_the_default() -> None:
    assert config.ANNOUNCE_NEW_OBJECTS is False
    assert Announcer().announce_new is False


def test_busy_room_is_quiet() -> None:
    """Chairs, tables and people that aren't in the way: not a word in half a minute."""
    a = Announcer(random.Random(0))
    room = scene(
        obj(1, "chair", "to your left"),
        obj(2, "chair", "to your right", nearness="close"),   # close, but to the side
        obj(3, "table", "ahead"),                             # ahead, but farther
        obj(4, "person", "ahead", appearance="in a red top"),
        obj(5, "person", "to your left"),
        obj(6, "cup", "ahead", nearness="close"),             # close ahead, not an obstacle
        obj(7, "wall", "to your right"),
    )
    for step in range(300):
        said = a.update(room, now=step * 0.1)
        assert said == [], (step, said)


def test_hazards_still_instant() -> None:
    a = Announcer(random.Random(0))
    said = a.update(scene(obj(1, "person", "ahead", approaching=True)), now=0.0)
    assert len(said) == 1 and said[0].hazard, said
    assert said[0].text == "Careful, someone's coming towards you, ahead of you."

    b = Announcer(random.Random(0))
    said = b.update(scene(obj(2, "pole", "ahead", nearness="close", closeness=0.9)), now=0.0)
    assert len(said) == 1 and said[0].hazard, said
    assert said[0].text == "Careful, there's a pole close in front of you."

    # A hazard in a busy room still gets through, and only the hazard is said.
    c = Announcer(random.Random(0))
    room = [obj(i, "chair", "to your left") for i in range(10, 15)]
    for t in (0.0, 1.0, 2.0):
        assert c.update(scene(*room), now=t) == []
    said = c.update(scene(*room, obj(20, "bus", "to your right", approaching=True)), now=3.0)
    assert [u.hazard for u in said] == [True], said


def test_descriptions_can_be_switched_back_on() -> None:
    a = Announcer(random.Random(0), announce_new=True)
    a.update(scene(obj(1)), now=0.0)
    said = a.update(scene(obj(1)), now=1.0)
    assert len(said) == 1 and not said[0].hazard


# ---------------- Tell me when you see... ----------------

def test_watch_words() -> None:
    assert watch_request("Tell me when you see a lift") == "elevator"
    assert watch_request("let me know if a bus comes") == "bus"
    assert watch_request("Look out for stairs, please") == "stairs"
    assert watch_request("keep an eye out for the glass door") == "glass door"
    assert watch_request("tell me when you see anyone") == "person"
    assert watch_request("what's around me?") is None
    assert watch_request("tell me a joke") is None          # nothing to watch for
    assert stop_watch_request("ok stop looking")
    assert thing_asked_about("are there any chairs here") == "chair"
    assert thing_asked_about("is there a kerb") == "curb"


def test_watch_fires_once() -> None:
    w = Watcher()
    w.watch("door", now=0.0)
    assert w.check(scene(obj(1, "chair")), now=1.0) is None
    said = w.check(scene(obj(1, "chair"), obj(2, "door", "to your right")), now=2.0)
    assert said == "There it is: a door on your right.", said
    assert w.watching is None
    assert w.check(scene(obj(2, "door", "to your right")), now=3.0) is None   # only once

    # Close, and a person.
    w.watch("person", now=0.0)
    said = w.check(scene(obj(3, "person", "ahead", nearness="close")), now=1.0)
    assert said == "There it is: someone ahead of you, and they're close.", said


def test_watch_gives_up() -> None:
    w = Watcher()
    w.watch("bus", now=0.0)
    assert w.check(scene(obj(1, "bus")), now=config.WATCH_TIMEOUT_S + 1) is None
    assert w.watching is None


def test_companion_sets_watch() -> None:
    companion, speaker, watcher = offline_companion()
    companion.respond("Tell me when you see a lift", "en", FRAME, scene())
    assert watcher.watching == "elevator"
    assert speaker.said == ["Okay, I'll tell you when I see an elevator."], speaker.said

    companion.respond("stop looking", "en", FRAME, scene())
    assert watcher.watching is None
    assert speaker.said[-1] == "Okay, I've stopped looking."


def test_brain_watch_tag() -> None:
    assert split_watch_tag("I'll keep an eye out. [watch: lift]") == ("I'll keep an eye out.", "elevator")
    assert split_watch_tag("[Watch: bus]") == ("", "bus")
    assert split_watch_tag("No tag here.") == ("No tag here.", None)
    assert split_watch_tag("Sure thing. [watch: unicorn]") == ("Sure thing.", None)

    companion, speaker, watcher = offline_companion()
    companion._say_brain_sentence("I'll keep looking for it.", "en")
    companion._say_brain_sentence("[watch: bus]", "en")
    assert speaker.said == ["I'll keep looking for it."], speaker.said   # tag never spoken
    assert watcher.watching == "bus"


# ---------------- Questions about the scene, offline ----------------

def test_local_answers() -> None:
    room = scene(obj(1, "chair", "ahead", nearness="close", closeness=0.9),
                 obj(2, "table", "to your left"),
                 obj(3, "door", "to your right"),
                 obj(4, "wall", "ahead"))
    cases = {
        "is there a chair in front of me?": "There's a chair ahead of you, and it's close.",
        "where's the door": "There's a door on your right, a bit farther away.",
        "is there a sofa?": "I can't see a sofa right now. "
                            "Ask me to tell you when I see one, and I'll keep looking.",
        "any stairs?": "I can't see any stairs right now. "
                       "Ask me to tell you when I see one, and I'll keep looking.",
        "anything near me?": "The nearest thing I can see is a chair ahead of you, and it's close.",
        "what's on my left?": "Right now I can see a table on your left.",
        "is the way clear?": "Careful, there's a chair close in front of you.",
    }
    for question, expected in cases.items():
        answer = local_reply(question, room, NOW)
        assert answer == expected, (question, answer)

    two_chairs = scene(obj(1, "chair", "to your left"), obj(2, "chair", "to your right"))
    assert local_reply("are there chairs?", two_chairs, NOW) == \
        "I can see two chairs, on your left and on your right."
    assert local_reply("can I walk straight?", scene(obj(1, "table", "ahead")), NOW) == \
        "I can see a table ahead of you, a bit farther away. I can miss things, so keep your cane going."
    # Old answers still work.
    assert local_reply("what's around me?", room, NOW).startswith("Right now I can see")
    assert local_reply("who's here?", scene(obj(5, "person", "ahead")), NOW).startswith("Someone")


def test_local_answers_follow_the_rules() -> None:
    rooms = [scene(), scene(obj(1, "person", "ahead", nearness="close", appearance="in a blue top")),
             scene(obj(1, "stairs", "ahead", nearness="close"), obj(2, "pole", "to your left"))]
    questions = ["is there a chair?", "any stairs?", "anything near me?", "what's on my right?",
                 "is the way clear?", "can I walk forward?", "where is the person?", "what's around?",
                 "क्या सामने रास्ता है?", "कहाँ है दरवाज़ा"]
    for room in rooms:
        for question in questions:
            answer = local_reply(question, room, NOW)
            if answer is None:
                continue
            assert not BANNED.search(answer), (question, answer)
            assert answer[0].isupper() and answer[-1] in ".?", (question, answer)


# ---------------- How Theia talks ----------------

SENTENCE = re.compile(r"[^.!?।]+[.!?।]+")
MACHINE = re.compile(r"as an ai|assist|great question|^sure\b|language model", re.IGNORECASE)
TOKEN_BUDGET = 3500


def test_examples_follow_the_rules() -> None:
    assert 25 <= len(examples.EXAMPLES) <= 30, len(examples.EXAMPLES)
    for said, sees, lang, reply, when in examples.EXAMPLES:
        spoken, _ = split_watch_tag(reply)
        assert not BANNED.search(spoken), reply
        assert not MACHINE.search(spoken), reply
        assert "*" not in spoken and "\n" not in spoken, reply
        if spoken != "-":
            sentences = SENTENCE.findall(spoken)
            assert 1 <= len(sentences) <= 3, (len(sentences), reply)
            assert "".join(sentences).strip() == spoken.strip(), reply  # nothing left over
        assert lang in ("en", "hi")
    # Hindi and Hinglish replies are written in Devanagari for the Hindi voice.
    for said, sees, lang, reply, when in examples.EXAMPLES:
        if lang == "hi":
            assert re.search(r"[\u0900-\u097F]", reply), reply


def test_examples_turns() -> None:
    turns = examples.example_turns()
    assert [t["role"] for t in turns] == ["user", "assistant"] * (len(examples.EXAMPLES) + 2)
    assert turns[0]["content"] == examples.START and turns[-2]["content"] == examples.END
    # Same format as a real question.
    said, sees, lang, reply, when = examples.EXAMPLES[1]
    assert turns[4]["content"] == f"[Time: {when}. Detector sees: {sees}. Language heard: {lang}.]\n{said}"
    # The serious-case helpline is in the guide, in words.
    assert "one four four one six" in style_guide.GUIDE and "Tele MANAS" in style_guide.GUIDE


class FakeOllama:
    """Records chat() calls and streams back a short answer."""

    def __init__(self) -> None:
        self.calls = []

    def chat(self, **request):
        self.calls.append(request)
        if request.get("format") == "json":
            return SimpleNamespace(message=SimpleNamespace(content='{"mood": "tired"}'))
        if not request.get("stream"):
            return SimpleNamespace(message=SimpleNamespace(content="Hi."))
        return iter([SimpleNamespace(done=False, prompt_eval_count=None,
                                     message=SimpleNamespace(content="Hello there. ")),
                     SimpleNamespace(done=True, prompt_eval_count=3210,
                                     message=SimpleNamespace(content="How are you?"))])


def local_brain(client) -> LocalBrain:
    b = LocalBrain.__new__(LocalBrain)   # skip __init__: no Ollama needed
    b.client = client
    b.system = style_guide.system_prompt()
    b.history = []
    b.last_prompt_tokens = 0
    return b


def test_both_brains_share_guide_and_examples() -> None:
    # Local brain: system prompt, then the examples, then the question.
    fake = FakeOllama()
    b = local_brain(fake)
    said = []
    answer = b.ask("hi", "en", FRAME, scene(), said.append)
    assert said == ["Hello there.", "How are you?"], said
    request = fake.calls[-1]
    messages = request["messages"]
    assert messages[0] == {"role": "system", "content": style_guide.system_prompt()}
    assert messages[1:-1] == examples.example_turns()
    assert messages[-1]["content"].endswith("]\nhi")
    assert request["options"]["num_ctx"] == config.LOCAL_CONTEXT == 8192
    assert b.last_prompt_tokens == 3210 and answer == "Hello there. How are you?"
    b.warm_up()
    assert fake.calls[-1]["options"]["num_ctx"] == config.LOCAL_CONTEXT  # same window: no reload

    # Claude brain: the same guide as the system prompt, the same examples first.
    sent = {}

    class FakeStream:
        text_stream = iter(["Hi there."])

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get_final_message(self):
            return SimpleNamespace(stop_reason="end_turn")

    def stream(**request):
        sent.update(request)
        return FakeStream()

    c = Brain.__new__(Brain)
    c.client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=stream)))
    c.system = style_guide.system_prompt()
    c.history = []
    c.ask("hi", "en", FRAME, scene(), lambda s: None)
    assert sent["system"][0]["text"] == style_guide.system_prompt()
    assert sent["messages"][:-1] == examples.example_turns()


def test_prompt_budget() -> None:
    memory = ("Likes: filter coffee, cricket on the radio. Takes the bus at nine on weekdays.\n"
              "Yesterday: felt low after a hard exam; open thread: exam results on Friday.")
    turns = examples.example_turns()
    text = style_guide.system_prompt(memory) + "".join(t["content"] for t in turns)
    tokens = style_guide.estimate_tokens(text, turns=len(turns) + 1)
    print(f"  prompt + examples + sample memory: about {tokens} tokens (budget {TOKEN_BUDGET})")
    assert tokens <= TOKEN_BUDGET, tokens


# ---------------- The user's mood ----------------

def test_mood_parsing() -> None:
    assert parse_mood('{"mood": "sad"}') == "sad"
    assert parse_mood('Sure! {"mood": "Happy"} ') == "happy"
    assert parse_mood('{"mood": "melancholy"}') == "unknown"
    assert parse_mood("no json here") == "unknown"
    assert parse_mood("") == "unknown"
    assert mood_from_words("ugh I'm so tired today") == "tired"
    assert mood_from_words("I feel really low") == "sad"
    assert mood_from_words("you're useless") == "angry"
    assert mood_from_words("aaj bahut khush hoon") == "happy"
    assert mood_from_words("what's around me?") == "unknown"
    assert mood_from_words("follow me") == "unknown"        # whole words only
    assert mood_from_words("I won't go there") == "unknown"
    assert mood_from_words("I passed my exam!") == "happy"
    assert mood_from_words("मैं बहुत उदास हूँ") == "sad"


def test_local_mood_reuses_the_conversation() -> None:
    fake = FakeOllama()
    b = local_brain(fake)
    b.ask("ugh, long day", "en", FRAME, scene(), lambda s: None)
    assert b.guess_mood() == "tired"
    request = fake.calls[-1]
    assert request["format"] == "json"
    assert request["messages"][-1] == {"role": "user", "content": MOOD_REQUEST}
    # Same start as the answer (guide, examples, history), so Ollama reuses it.
    assert request["messages"][:-1] == [{"role": "system", "content": b.system}] \
        + examples.example_turns() + b.history
    assert request["options"]["num_ctx"] == config.LOCAL_CONTEXT


class SlowMoodBrain:
    """Answers at once; takes a while to guess the mood."""

    def __init__(self) -> None:
        self.mood_started_after_answer = None

    def ask(self, text, lang, frame, scene, on_sentence, still_wanted=lambda: True):
        on_sentence("Long day, huh?")
        on_sentence("Sit down for a bit.")
        self.answered_at = time.monotonic()
        return "Long day, huh? Sit down for a bit."

    def guess_mood(self):
        self.mood_started_after_answer = time.monotonic() >= self.answered_at
        time.sleep(0.5)
        return "tired"


def test_mood_never_delays_or_speaks() -> None:
    speaker = FakeSpeaker()
    companion = Companion(speaker, remember=False)
    companion.brain = SlowMoodBrain()
    started = time.monotonic()
    companion.respond("ugh, long day", "en", FRAME, scene())
    while companion.thinking or len(speaker.said) < 2:
        time.sleep(0.01)
    assert time.monotonic() - started < 0.4, "the answer waited for the mood"
    assert speaker.said == ["Long day, huh?", "Sit down for a bit."]
    for _ in range(200):
        if companion.mood != "unknown":
            break
        time.sleep(0.01)
    assert companion.mood == "tired" and companion.moods == ["tired"]
    assert companion.brain.mood_started_after_answer
    assert speaker.said == ["Long day, huh?", "Sit down for a bit."]  # never spoken

    # Offline: keywords.
    companion, speaker, _ = offline_companion()
    companion.respond("I feel so low today", "en", FRAME, scene())
    for _ in range(200):
        if speaker.said:
            break
        time.sleep(0.01)
    assert companion.mood == "sad"
    assert not any("sad" in s for s in speaker.said)


# ---------------- The diary ----------------

TODAY = date(2026, 12, 21)
YESTERDAY = TODAY - timedelta(days=1)


def fresh_diary() -> Diary:
    if os.path.exists(config.DIARY_PATH):
        os.remove(config.DIARY_PATH)
    return Diary()


def test_diary_write_read_forget() -> None:
    d = fresh_diary()
    assert d.is_empty() and d.prompt_text(TODAY) == ""
    d.update(YESTERDAY, "sad", "Had a hard exam and felt low.", ["exam results on Friday"],
             ["takes the bus at nine"], ["talk less in the mornings"])
    # A day too old to keep.
    d.update(TODAY - timedelta(days=config.DIARY_DAYS_KEPT + 3), "happy", "Old news.", [], [], [])
    d.update(YESTERDAY, "sad", "Had a hard exam and felt low.", ["exam results on Friday"],
             ["takes the bus at nine", "Takes the bus at nine"], ["talk less in the mornings"])

    again = Diary()  # read back from the file
    assert [e["date"] for e in again.data["days"]] == [YESTERDAY.isoformat()]  # the old day is pruned
    assert again.data["profile"]["facts"] == ["takes the bus at nine"]      # no repeats
    text = again.prompt_text(TODAY)
    assert "About them: takes the bus at nine." in text
    assert "How they like you to be: talk less in the mornings." in text
    assert "Yesterday: seemed sad. Had a hard exam and felt low. Still open: exam results on Friday." in text
    with open(config.DIARY_PATH, encoding="utf-8") as f:
        assert json.load(f)["days"][0]["mood"] == "sad"                    # plain, readable JSON

    assert again.forget_day(YESTERDAY) and not again.forget_day(YESTERDAY)
    assert Diary().data["days"] == []
    again.forget_all()
    assert not os.path.exists(config.DIARY_PATH) and again.is_empty()


def test_broken_diary_is_kept_aside() -> None:
    fresh_diary()
    with open(config.DIARY_PATH, "w", encoding="utf-8") as f:
        f.write("{ not json")
    d = Diary()
    assert d.is_empty() and os.path.exists(config.DIARY_PATH + ".broken")
    os.remove(config.DIARY_PATH + ".broken")


def test_follow_up_only_when_worth_it() -> None:
    d = fresh_diary()
    assert d.follow_up_text(TODAY) == ""
    d.update(YESTERDAY, "happy", "A cheerful day.", [], [], [])
    assert d.follow_up_text(TODAY) == ""                      # nothing to ask about
    d.update(YESTERDAY, "sad", "Had a hard exam.", [], [], [])
    text = d.follow_up_text(TODAY)
    assert text == "yesterday they seemed sad (Had a hard exam)", text
    d.update(TODAY - timedelta(days=2), "okay", "", ["job interview on Friday"], [], [])
    assert "two days ago; still open: job interview on Friday" in d.follow_up_text(TODAY)
    d.mark_followed_up(TODAY)
    assert d.follow_up_text(TODAY) == ""                      # once a day
    d.forget_all()


def test_memory_words() -> None:
    assert memory_command("What do you remember about me?") == ("recall", "")
    assert memory_command("forget everything") == ("forget_all", "")
    assert memory_command("please forget yesterday") == ("forget_yesterday", "")
    assert memory_command("Theia, remember that I take the bus at nine.") == \
        ("remember", "I take the bus at nine")
    assert memory_command("do you remember the door?") is None
    assert memory_command("what's around me?") is None


class FakeBrain:
    """Says `reply`, guesses "okay", and writes the diary with `diary_json`."""

    def __init__(self, reply="How are you feeling today?", diary_json="{}", delay=0.0) -> None:
        self.reply, self.diary_json, self.delay = reply, diary_json, delay
        self.asked: list[str] = []
        self.tasks: list[str] = []
        self.system = ""
        self.history: list[dict] = []

    def ask(self, text, lang, frame, scene, on_sentence, still_wanted=lambda: True):
        self.asked.append(text)
        for sentence in SENTENCE.findall(self.reply) or [self.reply]:
            on_sentence(sentence.strip())
        return self.reply

    def guess_mood(self):
        return "okay"

    def json_task(self, instructions, content):
        self.tasks.append(content)
        time.sleep(self.delay)
        return self.diary_json


def memory_companion(brain=None) -> tuple[Companion, FakeSpeaker]:
    speaker = FakeSpeaker()
    companion = Companion(speaker, remember=True)
    companion.brain = brain
    return companion, speaker


def wait_until(condition, seconds=3.0) -> None:
    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        time.sleep(0.01)


def test_memory_voice_commands() -> None:
    fresh_diary()
    brain = FakeBrain()
    companion, speaker = memory_companion(brain)
    companion.respond("Remember that I take the bus at nine", "en", FRAME, scene())
    assert speaker.said[-1] == diary_module.REMEMBERED
    assert 'asked me to remember: "I take the bus at nine"' in companion.diary.data["profile"]["facts"]
    assert "I take the bus at nine" in brain.system          # the brain knows at once

    # Offline recall: read from the diary.
    companion.brain = None
    companion.respond("what do you remember about me?", "en", FRAME, scene())
    assert speaker.said[-1].startswith("Here's what I've noted about you:")

    # Forget everything: asks once, "no" keeps it, "yes" deletes the file.
    companion.respond("forget everything", "en", FRAME, scene())
    assert speaker.said[-1] == diary_module.FORGET_ALL_ASK
    companion.respond("no, keep it", "en", FRAME, scene())
    assert speaker.said[-1] == diary_module.KEPT_ALL and os.path.exists(config.DIARY_PATH)
    companion.respond("forget everything", "en", FRAME, scene())
    companion.respond("yes", "en", FRAME, scene())
    assert speaker.said[-1] == diary_module.FORGOT_ALL and not os.path.exists(config.DIARY_PATH)
    companion.respond("what do you remember about me?", "en", FRAME, scene())
    assert speaker.said[-1] == diary_module.NOTHING_REMEMBERED

    companion.respond("forget yesterday", "en", FRAME, scene())
    assert speaker.said[-1] == "I don't have anything from yesterday anyway."


def test_diary_written_by_the_brain() -> None:
    fresh_diary()
    written = json.dumps({"mood": "sad", "summary": "Worried about the exam results.",
                          "threads": ["exam results on Friday"],
                          "facts": ["studies engineering"], "preferences": []})
    brain = FakeBrain(reply="That sounds stressful. I'm here.", diary_json=written)
    companion, speaker = memory_companion(brain)
    for i in range(config.DIARY_WRITE_EVERY - 1):
        companion.respond(f"I'm worried about my exam, part {i}", "en", FRAME, scene())
        wait_until(lambda: not companion.thinking)
    wait_until(lambda: len(companion.exchanges) == config.DIARY_WRITE_EVERY - 1)
    assert brain.tasks == []                                   # not yet
    companion.respond("okay, bye Theia", "en", FRAME, scene())  # goodbye writes it now
    wait_until(lambda: bool(brain.tasks) and not companion.diary_thread.is_alive())
    assert "I'm worried about my exam, part 0" in brain.tasks[0]
    entry = Diary().entry(date.today())
    assert entry["mood"] == "sad" and entry["threads"] == ["exam results on Friday"]
    assert Diary().data["profile"]["facts"] == ["studies engineering"]
    # Nothing but text in the file.
    with open(config.DIARY_PATH, encoding="utf-8") as f:
        raw = f.read()
    assert "base64" not in raw and "image" not in raw

    # A brain that doesn't answer in JSON changes nothing.
    assert not diary_module.update_from_conversation(Diary(), FakeBrain(diary_json="sorry"),
                                                     date.today(), [("hi", "hey")], [])
    Diary().forget_all()


def test_quitting_never_hangs() -> None:
    fresh_diary()
    slow = FakeBrain(reply="Okay.", diary_json="{}", delay=5.0)
    companion, _ = memory_companion(slow)
    companion.respond("hello there", "en", FRAME, scene())
    wait_until(lambda: companion.exchanges)
    timeout = config.DIARY_WRITE_TIMEOUT_S
    config.DIARY_WRITE_TIMEOUT_S = 0.3
    try:
        started = time.monotonic()
        companion.close()
        assert time.monotonic() - started < 1.5
    finally:
        config.DIARY_WRITE_TIMEOUT_S = timeout


def test_morning_follow_up() -> None:
    # Something to follow up: one gentle line, once a day, never a hazard.
    d = fresh_diary()
    d.update(date.today() - timedelta(days=1), "sad", "Felt low after a hard exam.", [], [], [])
    brain = FakeBrain(reply="How are you feeling today? Yesterday sounded rough, want to talk about it?")
    companion, speaker = memory_companion(brain)
    companion.follow_up()
    wait_until(lambda: len(speaker.said) == 2)
    assert speaker.said == ["How are you feeling today?",
                            "Yesterday sounded rough, want to talk about it?"]
    assert "seemed sad (Felt low after a hard exam)" in brain.asked[0]
    companion.follow_up()
    time.sleep(0.1)
    assert len(brain.asked) == 1                               # once a day

    # The brain decides there's nothing worth saying: silence.
    d = fresh_diary()
    d.update(date.today() - timedelta(days=1), "tired", "Long day.", [], [], [])
    quiet = FakeBrain(reply="-")
    companion, speaker = memory_companion(quiet)
    companion.follow_up()
    wait_until(lambda: quiet.asked)
    time.sleep(0.1)
    assert quiet.asked and speaker.said == []

    # Nothing in the diary worth asking about: the brain isn't even asked.
    d = fresh_diary()
    d.update(date.today() - timedelta(days=1), "happy", "Great day.", [], [], [])
    idle = FakeBrain()
    companion, speaker = memory_companion(idle)
    companion.follow_up()
    time.sleep(0.1)
    assert idle.asked == [] and speaker.said == []

    # No brain: no follow-up (the fixed greeting is all).
    companion, speaker = memory_companion(None)
    companion.follow_up()
    assert speaker.said == []
    Diary().forget_all()


def test_both_brains_get_the_same_memory() -> None:
    d = fresh_diary()
    d.update(date.today() - timedelta(days=1), "tired", "A long day at college.", [],
             ["studies engineering"], ["talk less in the mornings"])
    expected = style_guide.system_prompt(d.prompt_text(date.today()))
    assert "What you remember about" in expected and "studies engineering" in expected

    # The companion hands the diary to whichever brain it loads.
    from conversation import companion as companion_module
    given = []
    real = companion_module.load_brain
    companion_module.load_brain = lambda memory="": given.append(memory) or FakeBrain()
    try:
        Companion(FakeSpeaker(), remember=True)
        Companion(FakeSpeaker(), remember=False)
    finally:
        companion_module.load_brain = real
    assert given == [d.prompt_text(date.today()), ""]

    # Both real brains build the same system prompt from it (no network needed).
    import ollama
    real_client = ollama.Client
    ollama.Client = lambda **kwargs: SimpleNamespace(show=lambda model: None)  # Ollama "running"
    os.environ.setdefault("ANTHROPIC_API_KEY", "test-key-not-used")
    try:
        assert LocalBrain(given[0]).system == Brain(given[0]).system == expected
    finally:
        ollama.Client = real_client
    Diary().forget_all()


def test_no_memory_in_server_mode() -> None:
    d = fresh_diary()
    d.add_fact("likes filter coffee")
    companion = Companion(FakeSpeaker(), remember=False)
    assert companion.diary is None
    companion.respond("remember that I like tea", "en", FRAME, scene())
    companion.close()
    assert Diary().data["profile"]["facts"] == ["likes filter coffee"]   # untouched
    assert "remember=False" in inspect.getsource(Session.__init__)
    # Switched off in config: no diary on the desktop either.
    remember = config.REMEMBER
    config.REMEMBER = False
    try:
        assert Companion(FakeSpeaker()).diary is None
    finally:
        config.REMEMBER = remember
    Diary().forget_all()


if __name__ == "__main__":
    for test in (test_quiet_is_the_default, test_busy_room_is_quiet, test_hazards_still_instant,
                 test_descriptions_can_be_switched_back_on, test_watch_words, test_watch_fires_once,
                 test_watch_gives_up, test_companion_sets_watch, test_brain_watch_tag,
                 test_local_answers, test_local_answers_follow_the_rules,
                 test_examples_follow_the_rules, test_examples_turns,
                 test_both_brains_share_guide_and_examples, test_prompt_budget,
                 test_mood_parsing, test_local_mood_reuses_the_conversation,
                 test_mood_never_delays_or_speaks, test_diary_write_read_forget,
                 test_broken_diary_is_kept_aside, test_follow_up_only_when_worth_it,
                 test_memory_words, test_memory_voice_commands, test_diary_written_by_the_brain,
                 test_quitting_never_hangs, test_morning_follow_up,
                 test_both_brains_get_the_same_memory, test_no_memory_in_server_mode):
        test()
        print(f"PASS {test.__name__}")
    print("Stage D+ smoke test passed.")
