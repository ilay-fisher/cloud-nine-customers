"""Detects when the agent is stuck so the run stops instead of hammering the site."""
from __future__ import annotations

from collections import Counter


class LoopGuard:
    def __init__(self, repeat_limit: int = 3):
        self.repeat_limit = repeat_limit
        self.states: list[str] = []
        self.moves: Counter = Counter()
        self.errors_in_row = 0

    def observe(self, state: str, action: dict, ok: bool) -> str | None:
        """Record one step. Returns a stop reason, or None to continue."""
        self.states.append(state)
        sig = (state, action.get("type"), action.get("elementId"), action.get("value") or "")
        self.moves[sig] += 1
        self.errors_in_row = 0 if ok else self.errors_in_row + 1

        if self.moves[sig] >= self.repeat_limit:
            return f"same action repeated {self.moves[sig]} times on the same screen"
        if len(self.states) >= self.repeat_limit and len(set(self.states[-self.repeat_limit:])) == 1 \
                and action.get("type") != "scroll":
            return f"no page change for {self.repeat_limit} steps"
        if len(self.states) >= 4 and self.states[-1] == self.states[-3] and self.states[-2] == self.states[-4] \
                and self.states[-1] != self.states[-2]:
            return "oscillating between two screens (A-B-A-B)"
        if self.errors_in_row >= 3:
            return "3 failed actions in a row"
        return None

    def warning(self, state: str) -> str | None:
        """A hint for the model before it repeats itself (one step before the hard stop)."""
        worst = max((n for (s, *_), n in self.moves.items() if s == state), default=0)
        if worst >= self.repeat_limit - 1:
            return "You already tried the same action on this screen. Choose something different or give_up."
        return None
