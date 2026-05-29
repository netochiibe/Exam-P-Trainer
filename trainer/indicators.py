"""Per-question timing indicators and solve status.

The indicator reflects the **last** attempt's duration against the user's
thresholds (in minutes, contiguous so there are no gaps):

    no attempts                         -> ⚪  neutral
    last_duration_sec <= gold_max_min   -> ⭐  fast
    last_duration_sec <= green_max_min  -> 🟢  on pace
    otherwise                           -> 🔴  slow

Optionally a small ✓/✗ marks whether that last attempt was correct.
"""

from __future__ import annotations

from typing import Any

NEUTRAL = "⚪"
GOLD = "⭐"
GREEN = "🟢"
RED = "🔴"


def indicator_emoji(last_duration_sec: float | None, settings: dict[str, Any]) -> str:
    """Map a last-attempt duration to its colour indicator."""
    if not last_duration_sec or last_duration_sec <= 0:
        return NEUTRAL
    if last_duration_sec <= settings["gold_max_min"] * 60:
        return GOLD
    if last_duration_sec <= settings["green_max_min"] * 60:
        return GREEN
    return RED


def status(qprogress: dict[str, Any] | None) -> str:
    """Solve status for filtering: ``solved`` / ``attempted`` / ``unsolved``."""
    if not qprogress or not qprogress.get("attempts"):
        return "unsolved"
    return "solved" if qprogress.get("solved") else "attempted"


def indicator(
    qprogress: dict[str, Any] | None,
    settings: dict[str, Any],
    with_correctness: bool = True,
) -> str:
    """Full indicator string for a question's progress: emoji + optional ✓/✗."""
    if not qprogress or not qprogress.get("attempts"):
        return NEUTRAL
    emoji = indicator_emoji(qprogress.get("last_duration_sec"), settings)
    if with_correctness:
        last_correct = qprogress["attempts"][-1].get("correct")
        emoji += " ✓" if last_correct else " ✗"
    return emoji
