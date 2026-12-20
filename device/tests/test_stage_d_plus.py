"""
Stage D+ smoke test: Theia as a friend.

Phase 1, quiet by default:
  - a busy room produces no speech; hazards still warn at once
  - "tell me when you see X" is said once, then Theia stops watching
  - "is there a chair?", "anything near me?", "what's on my left?" offline

No models, camera or microphone needed.

Run from the device folder:
    venv\\Scripts\\python.exe -m tests.test_stage_d_plus
"""

import random
from datetime import datetime

import numpy as np

import config
from alerts.announcer import Announcer
from alerts.watcher import Watcher
from conversation.companion import Companion, split_watch_tag
from conversation.local import local_reply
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


if __name__ == "__main__":
    for test in (test_quiet_is_the_default, test_busy_room_is_quiet, test_hazards_still_instant,
                 test_descriptions_can_be_switched_back_on, test_watch_words, test_watch_fires_once,
                 test_watch_gives_up, test_companion_sets_watch, test_brain_watch_tag,
                 test_local_answers, test_local_answers_follow_the_rules):
        test()
        print(f"PASS {test.__name__}")
    print("Stage D+ smoke test passed.")
