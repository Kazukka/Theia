"""
view_monitor.py - Tells the user when Theia can't see.

Silence must never be mistaken for "nothing there". So when the view is too
dark or the lens is covered, Theia says so, and says so again when it can see
again. A problem has to last VIEW_PROBLEM_S before it is announced (and so
does the recovery), so a passing shadow or a blink of the camera stays quiet.
"""

import time

import config
from persona import persona

MESSAGES = {"dark": persona.TOO_DARK, "blocked": persona.BLOCKED}


class ViewMonitor:
    def __init__(self) -> None:
        self.reported = "ok"          # what the user was last told
        self.candidate = "ok"         # what the camera shows right now
        self.candidate_since = 0.0

    def update(self, status: str, now: float | None = None) -> str | None:
        """status: "ok", "dark" or "blocked". Returns a sentence to say, or None."""
        now = time.monotonic() if now is None else now
        if status != self.candidate:
            self.candidate, self.candidate_since = status, now
        if self.candidate == self.reported or now - self.candidate_since < config.VIEW_PROBLEM_S:
            return None
        self.reported = self.candidate
        return MESSAGES.get(self.reported, persona.VIEW_OK)

    @property
    def can_see(self) -> bool:
        """False while the user has been told the view is bad."""
        return self.reported == "ok"
