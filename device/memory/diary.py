"""
diary.py - What Theia remembers about the user from day to day.

A plain, human-readable JSON file (config.DIARY_PATH, never committed):

    {
      "profile": {
        "facts": ["takes the bus at nine on weekdays", "likes filter coffee"],
        "preferences": ["talk less in the mornings"]
      },
      "days": [
        {"date": "2026-12-20", "mood": "sad",
         "summary": "Had a hard exam and felt low in the evening.",
         "threads": ["exam results on Friday"]}
      ],
      "last_follow_up": "2026-12-21"
    }

Text only: never photos or audio. Only the last DIARY_DAYS_KEPT days are kept.

Writing: every few exchanges and on goodbye, the brain reads the recent
conversation and returns the updated day entry and profile as JSON
(update_from_conversation). Reading: prompt_text() goes into the system
prompt, follow_up_text() feeds the morning follow-up.
"""

import json
import os
import threading
from collections import Counter
from datetime import date, timedelta

import config
from conversation.mood import MOODS, parse_mood

LOW_MOODS = {"sad", "stressed", "tired", "angry"}
NUMBER_WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven"]

NOTHING_REMEMBERED = "I don't really know much about you yet. Tell me things, and I'll remember them."
FORGET_ALL_ASK = "Do you want me to forget everything I remember about you? Say yes to confirm."
FORGOT_ALL = "Done. I've forgotten everything I knew about you."
KEPT_ALL = "Okay, I'll keep everything."
FORGOT_DAY = "Okay, I've forgotten {day}."
NOTHING_THAT_DAY = "I don't have anything from {day} anyway."
REMEMBERED = "Got it, I'll remember that."


def _empty() -> dict:
    return {"profile": {"facts": [], "preferences": []}, "days": []}


def _strings(items, limit: int) -> list[str]:
    """Clean a list of short texts from the brain: strings only, no repeats."""
    out, seen = [], set()
    for item in items if isinstance(items, list) else []:
        text = str(item).strip()
        if text and text.lower() not in seen:
            seen.add(text.lower())
            out.append(text)
    return out[-limit:]


def day_name(day: date, today: date) -> str:
    """"today", "yesterday", "two days ago", or "Monday 14 December"."""
    ago = (today - day).days
    if ago == 0:
        return "today"
    if ago == 1:
        return "yesterday"
    if 1 < ago < len(NUMBER_WORDS):
        return f"{NUMBER_WORDS[ago]} days ago"
    return day.strftime("%A %d %B").replace(" 0", " ")


class Diary:
    def __init__(self, path: str | None = None) -> None:
        self.path = path or config.DIARY_PATH  # looked up now, so tests can point it elsewhere
        self.lock = threading.Lock()  # written from background threads
        self.data = self._load()

    # ---------------- File ----------------

    def _load(self) -> dict:
        if not os.path.exists(self.path):
            return _empty()
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            data.setdefault("profile", {}).setdefault("facts", [])
            data["profile"].setdefault("preferences", [])
            data.setdefault("days", [])
            return data
        except (OSError, ValueError, AttributeError) as error:
            # Keep the broken file for a human to look at; start a fresh diary.
            print(f"Diary unreadable ({error}); starting a new one.")
            os.replace(self.path, self.path + ".broken")
            return _empty()

    def save(self) -> None:
        """Write the whole file at once, so a crash never leaves half a diary."""
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        temp = self.path + ".tmp"
        with open(temp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
        os.replace(temp, self.path)

    # ---------------- Reading ----------------

    def entry(self, day: date) -> dict | None:
        for e in self.data["days"]:
            if e.get("date") == day.isoformat():
                return e
        return None

    def recent(self, today: date, days: int, include_today: bool = True) -> list[tuple[date, dict]]:
        """Entries from the last `days` days, oldest first."""
        out = []
        for e in self.data["days"]:
            try:
                day = date.fromisoformat(e["date"])
            except (KeyError, ValueError):
                continue
            ago = (today - day).days
            if 0 <= ago < days and (include_today or ago > 0):
                out.append((day, e))
        return sorted(out, key=lambda pair: pair[0])

    def is_empty(self) -> bool:
        p = self.data["profile"]
        return not (p["facts"] or p["preferences"] or self.data["days"])

    def prompt_text(self, today: date) -> str:
        """Short background for the system prompt ("" if nothing)."""
        p = self.data["profile"]
        lines = []
        if p["facts"]:
            lines.append("About them: " + "; ".join(p["facts"]) + ".")
        if p["preferences"]:
            lines.append("How they like you to be: " + "; ".join(p["preferences"]) + ".")
        for day, e in self.recent(today, config.DIARY_DAYS_IN_PROMPT):
            line = f"{day_name(day, today).capitalize()}: "
            if e.get("mood") and e["mood"] != "unknown":
                line += f"seemed {e['mood']}. "
            line += e.get("summary", "").strip()
            if e.get("threads"):
                line += " Still open: " + "; ".join(e["threads"]) + "."
            lines.append(line.strip())
        return "\n".join(lines)

    def follow_up_text(self, today: date) -> str:
        """Something from recent days worth gently asking about, or "".

        Only once a day, and only for a low mood or an open thread.
        """
        if self.data.get("last_follow_up") == today.isoformat():
            return ""
        parts = []
        for day, e in self.recent(today, config.FOLLOW_UP_DAYS + 1, include_today=False):
            low = e.get("mood") in LOW_MOODS
            if not (low or e.get("threads")):
                continue
            part = day_name(day, today)
            if low:
                part += f" they seemed {e['mood']}"
            if e.get("summary"):
                part += f" ({e['summary'].strip().rstrip('.')})"
            if e.get("threads"):
                part += "; still open: " + ", ".join(e["threads"])
            parts.append(part)
        return "; ".join(parts)

    def spoken_summary(self, today: date) -> str:
        """"What do you remember about me?" without the brain."""
        p = self.data["profile"]
        sentences = []
        if p["facts"]:
            sentences.append("Here's what I've noted about you: " + "; ".join(p["facts"][-3:]) + ".")
        recent = self.recent(today, config.DIARY_DAYS_IN_PROMPT, include_today=False)
        if recent:
            day, e = recent[-1]
            if e.get("summary"):
                sentences.append(f"{day_name(day, today).capitalize()}: {e['summary'].strip()}")
        return " ".join(sentences) if sentences else NOTHING_REMEMBERED

    # ---------------- Writing ----------------

    def update(self, today: date, mood: str, summary: str, threads, facts, preferences) -> None:
        """Replace today's entry, merge the profile, drop days that are too old."""
        with self.lock:
            entry = self.entry(today)
            if entry is None:
                entry = {"date": today.isoformat()}
                self.data["days"].append(entry)
            entry["mood"] = mood if mood in MOODS else "unknown"
            if summary:
                entry["summary"] = summary.strip()
            entry["threads"] = _strings(threads, config.DIARY_MAX_ITEMS)
            p = self.data["profile"]
            p["facts"] = _strings(facts, config.DIARY_MAX_ITEMS)
            p["preferences"] = _strings(preferences, config.DIARY_MAX_ITEMS)
            oldest = (today - timedelta(days=config.DIARY_DAYS_KEPT - 1)).isoformat()
            self.data["days"] = sorted((e for e in self.data["days"] if e.get("date", "") >= oldest),
                                       key=lambda e: e["date"])
            self.save()

    def add_fact(self, fact: str) -> None:
        """"Remember I take the bus at nine": stored straight away."""
        with self.lock:
            facts = self.data["profile"]["facts"]
            self.data["profile"]["facts"] = _strings(facts + [fact], config.DIARY_MAX_ITEMS)
            self.save()

    def mark_followed_up(self, today: date) -> None:
        with self.lock:
            self.data["last_follow_up"] = today.isoformat()
            self.save()

    def forget_day(self, day: date) -> bool:
        with self.lock:
            before = len(self.data["days"])
            self.data["days"] = [e for e in self.data["days"] if e.get("date") != day.isoformat()]
            self.save()
            return len(self.data["days"]) < before

    def forget_all(self) -> None:
        """Delete the file; nothing is left on the laptop."""
        with self.lock:
            self.data = _empty()
            if os.path.exists(self.path):
                os.remove(self.path)


# ---------------- Asking the brain to write today's entry ----------------

DIARY_INSTRUCTIONS = f"""You keep Theia's private diary about {config.USER_NAME}, the blind or low-vision person Theia walks with. You get today's entry and the profile as they are now, the moods guessed today, and the latest conversation. Return the updated versions as JSON only:

{{"mood": "<one of {', '.join(MOODS)}: their overall mood today>",
  "summary": "<one or two short sentences about their day so far, in plain words>",
  "threads": ["<things worth gently following up later, e.g. exam results on Friday>"],
  "facts": ["<the full updated list of things they shared about themselves, e.g. takes the bus at nine>"],
  "preferences": ["<the full updated list of how they want Theia to behave, e.g. talk less in the mornings>"]}}

Rules:
- Text only. Short phrases. Write numbers in words.
- Write about them as "they", never "he", "she", "his" or "her". Start facts with a verb, without their name: "drinks filter coffee every morning".
- Facts are lasting things about them (habits, studies, likes). Today's events, like a test they failed, go in the summary, and things still to come, like results on Friday, go in threads.
- Keep existing facts, preferences and threads unless the conversation changes or settles them; drop a thread once it is resolved.
- Only facts about {config.USER_NAME} that they said themselves or asked you to remember. Never descriptions of other people, never anything about anyone's looks, gender or identity.
- If they asked you not to remember or not to talk about something, leave it out completely.
- Don't invent anything. If nothing new happened, return what you were given."""


def update_from_conversation(diary: Diary, brain, today: date, exchanges: list[tuple[str, str]],
                             moods: list[str]) -> bool:
    """Ask the brain to update today's entry and the profile. True if saved."""
    entry = diary.entry(today) or {}
    current = {
        "mood": entry.get("mood", "unknown"),
        "summary": entry.get("summary", ""),
        "threads": entry.get("threads", []),
        "facts": diary.data["profile"]["facts"],
        "preferences": diary.data["profile"]["preferences"],
    }
    talk = "\n".join(f"{config.USER_NAME}: {said}\nTheia: {answer}" for said, answer in exchanges)
    content = (f"Today's entry and profile now:\n{json.dumps(current, ensure_ascii=False)}\n\n"
               f"Moods guessed today: {', '.join(moods) or 'none'}\n\n"
               f"Latest conversation:\n{talk}")
    raw = brain.json_task(DIARY_INSTRUCTIONS, content)
    try:
        start, end = raw.index("{"), raw.rindex("}") + 1
        new = json.loads(raw[start:end])
    except ValueError:
        print("Diary: the brain's answer wasn't JSON; nothing saved.")
        return False
    if not isinstance(new, dict):
        return False
    mood = parse_mood(json.dumps({"mood": new.get("mood", "")}))
    diary.update(today, mood, str(new.get("summary", "")), new.get("threads", current["threads"]),
                 new.get("facts", current["facts"]), new.get("preferences", current["preferences"]))
    return True


def update_mood_only(diary: Diary, today: date, moods: list[str]) -> None:
    """Without a brain: at least keep today's most common mood."""
    if not moods:
        return
    entry = diary.entry(today) or {}
    p = diary.data["profile"]
    diary.update(today, Counter(moods).most_common(1)[0][0], entry.get("summary", ""),
                 entry.get("threads", []), p["facts"], p["preferences"])
