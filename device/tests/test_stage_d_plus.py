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

No models, camera or microphone needed.

Run from the device folder:
    venv\\Scripts\\python.exe -m tests.test_stage_d_plus
"""

import random
import re
import time
from datetime import datetime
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
from conversation.words import stop_watch_request, thing_asked_about, watch_request
from tests.test_stage_b import BANNED, obj, scene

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
    companion = Companion(speaker)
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
    companion = Companion(speaker)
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


if __name__ == "__main__":
    for test in (test_quiet_is_the_default, test_busy_room_is_quiet, test_hazards_still_instant,
                 test_descriptions_can_be_switched_back_on, test_watch_words, test_watch_fires_once,
                 test_watch_gives_up, test_companion_sets_watch, test_brain_watch_tag,
                 test_local_answers, test_local_answers_follow_the_rules,
                 test_examples_follow_the_rules, test_examples_turns,
                 test_both_brains_share_guide_and_examples, test_prompt_budget,
                 test_mood_parsing, test_local_mood_reuses_the_conversation,
                 test_mood_never_delays_or_speaks):
        test()
        print(f"PASS {test.__name__}")
    print("Stage D+ smoke test passed.")
