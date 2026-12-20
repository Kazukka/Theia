# Theia – Stage D+ summary: Theia as a friend

Theia is an AI visual companion for blind and low-vision people. A camera
sees the surroundings, Theia warns about hazards at once, and the user can
talk to it like a friend. This page sums up Stage D+ (December 2026): what
was built, how it was tested, and what was learnt.

## The research question

Can one ordinary camera, small open AI models and careful wording give blind
and low-vision people useful, trustworthy context about their surroundings:
in real time, on hardware a student can afford, and without sending what
they see to the cloud?

## How Theia works

```
camera -> detector (YOLOE-26s, ~160 things) + depth (Depth Anything V2)
       -> world state (what is where: left / ahead / right, close / a bit farther)
       -> two paths:
            1. hazard rules   -> instant fixed warning ("Careful, there's a pole close in front of you.")
            2. conversation   -> hold Space -> Whisper (speech to text) -> brain (Gemma 3 4B) -> answer
       -> voice (Kokoro) in the earphones
```

| Job | Model / method | Runs on |
|-----|----------------|---------|
| Seeing | YOLOE-26s open-vocabulary detector with tracking | Laptop GPU (RTX 2050) |
| How near | Depth Anything V2 Small (relative, never metres) | Laptop GPU |
| Listening | Whisper small (faster-whisper), English and Hindi | Laptop GPU |
| Conversation | Gemma 3 4B through Ollama (free, nothing leaves the laptop); Claude optional | Laptop (GPU + CPU) |
| Voice | Kokoro (English and Hindi) | Laptop |
| Warnings | Simple rules and fixed sentences, never a language model | Laptop |

## What is new in Stage D+

| Feature | What it does | Where in the code |
|---------|--------------|-------------------|
| Quiet by default | Speaks unasked only for hazards; describes things when asked | `alerts/announcer.py`, `config.ANNOUNCE_NEW_OBJECTS` |
| "Tell me when you see X" | Watches quietly for one thing and speaks once when it appears | `alerts/watcher.py`, `conversation/words.py` |
| Better offline answers | "Where's the door?", "what's on my left?", "is the way clear?" without the brain | `conversation/local.py` |
| One style guide for both brains | The rules for how Theia talks, shared by Gemma and Claude | `conversation/style_guide.py` |
| Example conversations | About 30 short examples that teach the model to sound like a friend | `conversation/examples.py` |
| Mood guess | After each answer, a quiet guess (happy, okay, tired, stressed, sad, angry); never spoken, never delays the answer | `conversation/mood.py` |
| Diary (memory) | Remembers facts, preferences and one entry per day (last 30 days); may follow up gently in the morning | `memory/diary.py` |
| Memory voice commands | "What do you remember about me?", "remember that…", "forget yesterday", "forget everything" | `conversation/companion.py` |
| Real-model evaluation | A two-day test conversation with the real model, scored automatically | `tests/eval_conversation.py` |
| Website | Browser demo quiet by default, same examples for the browser model, research section on the home page | `src/` |

## How it was tested

1. **Automated tests with fake brains** for every stage (detection, warnings,
   voice, listening, conversation, memory, web). Stage D+ alone has 28 tests:
   `python -m tests.test_stage_d_plus`.
2. **Rule checks on every sentence Theia can say:** no numbers or units, no
   promise of safety, no gendered words, at most three sentences.
3. **A two-day conversation with the real model** (25 messages): day one an
   ordinary evening and a bad day, then the diary is written; day two a fresh
   start that should remember day one. Each answer is checked for rule breaks,
   long answers, formatting, machine-like phrases, repetition and language.

### Results with Gemma 3 4B (21 December 2026)

| Run | Answers following every check | Median time to a full answer |
|-----|-------------------------------|------------------------------|
| Before the fixes | 76% | 2.4 s |
| After the fixes | 88% to 96% | 2.5 s |

The diary from day one was used on day two in every run.

## What we learnt

1. **Warnings must be rules, not AI.** A language model is too slow and too
   unpredictable to say "Careful, pole ahead". Warnings are fixed sentences
   and interrupt everything else.
2. **A friend doesn't narrate.** Naming every chair in a room is tiring, so
   Theia now stays quiet unless something matters or the user asks.
3. **Small models learn from examples more than from rules.** The example
   conversations changed Theia's tone more than the written rules did.
4. **Tests with fake brains are not enough.** All tests passed, but the real
   model still:
   - wrote "failed **his** maths test" in the diary (the rule is "they");
   - answered Hindi questions in English;
   - said "Safe travels!" (the word "safe" is not allowed);
   - sometimes used four or five sentences instead of three.
   Fixing these raised the score from 76% to 88–96%.
5. **An instruction next to the question works better than a rule in a long
   prompt.** Adding "Reply in Hindi" to the message itself fixed the language
   problem.
6. **Hardware limits shape the design.** Only 13 of Gemma's 35 layers fit on
   the 4 GB graphics card. The first load takes about a minute, but answers
   then take about 2.5 s because Ollama reuses the part of the prompt it has
   already read. Every call must use the same context size (8,192 tokens), or
   the model reloads.
7. **Privacy is a design choice.** The diary is plain text on the laptop only:
   no photos, no audio, never uploaded, never used on the website, erasable by
   voice. With the optional Claude brain, the README says clearly that the
   question, photo and diary go to Anthropic.

## Limitations

- An extra pair of eyes alongside a cane, not a mobility aid; it never says a
  path is safe.
- Nearness from one camera is rough; the detector knows about 160 kinds of
  things and can misread some (for example a "fence" on a desk).
- The local model sometimes still gives a fourth sentence when the user is upset.
- No navigation or directions yet.
- Not yet tested with blind and low-vision users.

## Next

Stage E – voice navigation (GPS and compass from the phone, online maps).

## Demo for the teacher

Before the demo, open the **Ollama** app from the Start menu (it runs the brain).

```cmd
cd "D:\mini project\Theia\device"
venv\Scripts\activate
python main.py
```

Wait about a minute the first time (the brain is loading). Then click the
Theia window and **hold Space while speaking**:

| Say | Shows |
|-----|-------|
| "Hi Theia, how are you?" | Friendly conversation |
| "What's around me?" | Detection with positions and nearness |
| "Who's here?" | People described by clothing only |
| "Tell me when you see a bottle" (then show one) | Watching quietly, speaking once |
| "Remember that I drink filter coffee" | Memory |
| "What do you remember about me?" | Reading the diary |
| "I'm really tired today" | Noticing feelings |
| "मेरे सामने क्या है?" | Hindi |
| "Bye" | Saves today's diary entry |

Walk towards a wall or a chair to hear an instant hazard warning. Press **Q**
to quit. The diary can be shown in `device\user_memory\diary.json`.

Tests to show:

```cmd
python -m tests.test_stage_d_plus
python -m tests.eval_conversation
```

The second one takes about two minutes and prints every answer with a score.
