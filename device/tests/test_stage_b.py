"""
Stage B smoke test: persona wording rules, the announcer, the view monitor,
the speaker's interrupt logic, and every installed voice engine (with time
to first audio). No sound is played: a silent fake player stands in for the
speakers.

Run from the device folder:
    venv\\Scripts\\python.exe -m tests.test_stage_b
"""

import random
import re
import time
from datetime import datetime

import numpy as np

import config
from alerts.announcer import Announcer
from alerts.view_monitor import ViewMonitor
from persona import persona
from vision.view_check import check_view
from voice.engines import ENGINES
from voice.speaker import Speaker
from world_state import Scene, SceneObject

BANNED = re.compile(r"\d|metre|meter|feet|\bsafe|all clear|path is clear|nothing ahead"
                    r"|don't worry|guarantee|#|confidence|dining table|potted",
                    re.IGNORECASE)


def all_sentences() -> list[str]:
    """Everything the persona can say, plus a few hundred random descriptions."""
    rng = random.Random(1)
    out = []
    for hour in range(24):
        for _ in range(5):
            now = datetime(2026, 1, 1, hour)
            out += [persona.greeting("Ankit", now, rng), persona.goodbye("Ankit", now, rng)]
    out += persona.fixed_phrases(config.USEFUL_CLASSES)
    positions = list(persona.PLACES)
    for _ in range(300):
        items = [(rng.choice(config.USEFUL_CLASSES), rng.choice(positions))
                 for _ in range(rng.randint(1, 6))]
        out.append(persona.describe_new(items, rng))
    return out


def test_persona_rules() -> None:
    for sentence in all_sentences():
        assert not BANNED.search(sentence), sentence
        assert " tv" not in sentence, sentence  # raw label; "a TV" is fine
        assert sentence[0].isupper() and sentence[-1] in ".?", sentence
    for warning in persona.fixed_phrases(config.USEFUL_CLASSES):
        assert "?" not in warning, warning  # no playful questions in warnings


def test_persona_examples() -> None:
    rng = random.Random(0)
    text = persona.describe_new([("chair", "to your left"), ("person", "ahead"),
                                 ("person", "ahead")], rng)
    assert "a chair on your left" in text and "two people ahead of you" in text, text
    assert persona.hazard_approaching("person", "ahead") == \
        "Careful, someone's coming towards you, ahead of you."
    assert persona.greeting("Ankit", datetime(2026, 1, 1, 8), rng).startswith("Good morning, Ankit")


def obj(track_id, label="chair", position="to your left", nearness="a bit farther",
        approaching=False, closeness=0.3) -> SceneObject:
    return SceneObject(track_id=track_id, label=label, confidence=0.9, box=(0, 0, 10, 10),
                       offset=0.0, closeness=closeness, position=position,
                       nearness=nearness, approaching=approaching)


def scene(*objects) -> Scene:
    return Scene(objects=tuple(objects), updated_at=0.0)


def test_announcer_once_and_cooldowns() -> None:
    a = Announcer(random.Random(0))
    chair = obj(1)
    assert a.update(scene(chair), now=0.0) == []            # not confirmed yet
    said = a.update(scene(chair), now=1.0)
    assert len(said) == 1 and not said[0].hazard             # announced once...
    assert a.update(scene(chair), now=5.0) == []             # ...and only once
    # Another chair (new track ID) soon after: same-kind cooldown keeps it quiet.
    a.update(scene(chair, obj(2)), now=6.0)
    assert a.update(scene(chair, obj(2)), now=7.0) == []
    # A different kind of object is still announced.
    person = obj(3, label="person", position="ahead")
    a.update(scene(chair, person), now=7.0)
    said = a.update(scene(chair, person), now=8.0)
    assert len(said) == 1 and "someone" in said[0].text.lower(), said

    # Announcements are at least ANNOUNCE_GAP_S apart.
    b = Announcer(random.Random(0))
    b.update(scene(obj(10)), now=0.0)
    assert b.update(scene(obj(10)), now=1.0)                 # chair announced at t=1
    p = obj(11, label="person", position="ahead")
    b.update(scene(obj(10), p), now=1.1)
    assert b.update(scene(obj(10), p), now=2.0) == []        # within ANNOUNCE_GAP_S of t=1
    assert b.update(scene(obj(10), p), now=1.0 + config.ANNOUNCE_GAP_S)


def test_announcer_hazards() -> None:
    a = Announcer(random.Random(0))
    near = obj(5, label="chair", position="ahead", nearness="close", closeness=0.9)
    coming = obj(6, label="person", position="to your right", approaching=True, closeness=0.5)
    said = a.update(scene(near, coming), now=0.0)
    assert said[0].hazard and "coming towards you" in said[0].text   # approaching wins
    said = a.update(scene(near, coming), now=0.1)
    assert said[0].hazard and "close in front of you" in said[0].text
    assert a.update(scene(near, coming), now=1.0) == []              # both on cooldown
    said = a.update(scene(near, coming), now=config.HAZARD_COOLDOWN_S + 0.1)
    assert said and said[0].hazard                                   # cooldown over


def test_view_monitor() -> None:
    v = ViewMonitor()
    assert v.update("dark", now=0.0) is None
    assert v.update("ok", now=0.5) is None                  # a short blip stays quiet
    assert v.update("dark", now=1.0) is None
    assert v.update("dark", now=1.0 + config.VIEW_PROBLEM_S) == persona.TOO_DARK
    assert not v.can_see
    assert v.update("dark", now=10.0) is None               # said once, not repeated
    v.update("ok", now=11.0)
    assert v.update("ok", now=11.0 + config.VIEW_PROBLEM_S) == persona.VIEW_OK
    assert v.can_see


def test_check_view() -> None:
    black = np.zeros((720, 1280, 3), np.uint8)
    flat = np.full((720, 1280, 3), 128, np.uint8)
    busy = np.random.default_rng(0).integers(0, 255, (720, 1280, 3), dtype=np.uint8)
    assert check_view(black) == "dark"
    assert check_view(flat) == "blocked"
    assert check_view(busy) == "ok"


class FakeEngine:
    name = "fake"

    def synthesize(self, text):
        return np.zeros(1000, np.float32), 4000  # a quarter of a second of silence


class FakePlayer:
    """Pretends to play: 'plays' for the audio's real duration, records what played."""

    def __init__(self):
        self.played, self.end = [], 0.0

    def play(self, samples, rate):
        self.played.append(len(samples))
        self.end = time.monotonic() + len(samples) / rate

    def is_playing(self):
        return time.monotonic() < self.end

    def stop(self):
        self.end = 0.0


def test_speaker_interrupts(tmp_dir) -> None:
    player = FakePlayer()
    speaker = Speaker(FakeEngine(), player, cache_dir=tmp_dir)
    warning = "Careful, someone's coming towards you, ahead of you."
    speaker.prepare([warning])
    speaker.cache[warning] = (np.zeros(123, np.float32), 4000)  # recognisable length
    speaker.start()
    speaker.say("One. Two. Three. Four.")
    time.sleep(0.1)                       # "One." is playing now
    speaker.alert(warning)
    assert speaker.wait_until_idle(timeout=3)
    assert player.played[-1] == 123, player.played        # the warning played last...
    assert len(player.played) <= 3, player.played         # ...and the rest was dropped
    assert speaker.last_latency < 0.1, speaker.last_latency
    speaker.close()


def test_engines_and_first_audio(tmp_dir) -> None:
    sentence = "Good evening, Ankit. There's a chair on your left and someone ahead of you."
    warning = persona.hazard_approaching("person", "ahead")
    print("  engine           load    first audio (sentence)   cached warning")
    for key, cls in ENGINES.items():
        try:
            started = time.perf_counter()
            engine = cls()
            load = time.perf_counter() - started
        except Exception as error:
            print(f"  {key:<15}  not available: {error}")
            continue
        samples, rate = engine.synthesize("Warm up.")
        assert samples.dtype == np.float32 and np.abs(samples).max() <= 1.0 and rate > 0

        player = FakePlayer()
        speaker = Speaker(engine, player, cache_dir=tmp_dir)
        speaker.prepare([warning])
        speaker.start()
        speaker.say(sentence)
        assert speaker.wait_until_idle(timeout=30)
        first = speaker.last_latency
        speaker.alert(warning)
        assert speaker.wait_until_idle(timeout=30)
        print(f"  {key:<15}  {load:4.1f} s  {first * 1000:6.0f} ms"
              f"                {speaker.last_latency * 1000:5.1f} ms")
        speaker.close()


if __name__ == "__main__":
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        for test in (test_persona_rules, test_persona_examples, test_announcer_once_and_cooldowns,
                     test_announcer_hazards, test_view_monitor, test_check_view):
            test()
            print(f"PASS {test.__name__}")
        for test in (test_speaker_interrupts, test_engines_and_first_audio):
            test(tmp)
            print(f"PASS {test.__name__}")
    print("Stage B smoke test passed.")
