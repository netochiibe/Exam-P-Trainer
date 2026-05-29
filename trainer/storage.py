"""Loading questions and reading/writing the local progress JSON.

All persistence flows through this module. Questions are read-only generated
data; progress is the user's mutable state. There is no database — a single
local JSON file (``data/progress.json``) holds everything that must survive an
app restart.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import streamlit as st

DATA_DIR = Path("data")
QUESTIONS_PATH = DATA_DIR / "questions.json"
PROGRESS_PATH = DATA_DIR / "progress.json"

# Defaults written when no progress file exists yet. Mirrors the schema in
# CLAUDE.md; thresholds are in minutes and stay contiguous (gold <= green).
DEFAULT_SETTINGS: dict[str, Any] = {
    "default_show_options": False,
    "target_minutes": 6,
    "gold_max_min": 3,
    "green_max_min": 6,
}


def now_iso() -> str:
    """UTC timestamp string for attempt/exam records."""
    return datetime.now(timezone.utc).isoformat()


def _default_progress() -> dict[str, Any]:
    return {"settings": dict(DEFAULT_SETTINGS), "progress": {}, "exams": []}


@st.cache_data(show_spinner=False)
def load_questions() -> list[dict[str, Any]]:
    """Load the generated question metadata. Empty list if not built yet."""
    if not QUESTIONS_PATH.exists():
        return []
    with QUESTIONS_PATH.open(encoding="utf-8") as fh:
        return json.load(fh)


def load_progress() -> dict[str, Any]:
    """Read progress from disk, creating defaults (and the file) if missing."""
    if not PROGRESS_PATH.exists():
        data = _default_progress()
        save_progress(data)
        return data
    with PROGRESS_PATH.open(encoding="utf-8") as fh:
        data = json.load(fh)
    # Backfill any settings keys added after the file was first written.
    merged = dict(DEFAULT_SETTINGS)
    merged.update(data.get("settings", {}))
    data["settings"] = merged
    data.setdefault("progress", {})
    data.setdefault("exams", [])
    return data


def save_progress(data: dict[str, Any]) -> None:
    """Persist the full progress dict to disk."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with PROGRESS_PATH.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)


def reset_progress() -> dict[str, Any]:
    """Wipe progress back to defaults and persist."""
    data = _default_progress()
    save_progress(data)
    return data


def _empty_qprogress() -> dict[str, Any]:
    return {"attempts": [], "last_duration_sec": 0, "best_duration_sec": 0, "solved": False}


def question_progress(progress: dict[str, Any], qid: int) -> dict[str, Any] | None:
    """The progress record for a question, or None if never attempted."""
    return progress.get("progress", {}).get(str(qid))


def record_attempt(
    progress: dict[str, Any],
    qid: int,
    selected: str,
    correct: bool,
    duration_sec: float,
    persist: bool = True,
) -> dict[str, Any]:
    """Append an attempt, update derived fields, and persist.

    ``best_duration_sec`` tracks the fastest *correct* solve; ``solved`` latches
    True once any attempt is correct. Mutates ``progress`` in place (the same
    dict held in session state) so the UI sees the update immediately.
    """
    qp = progress.setdefault("progress", {}).setdefault(str(qid), _empty_qprogress())
    duration = int(round(duration_sec))
    qp["attempts"].append(
        {"duration_sec": duration, "selected": selected, "correct": correct, "ts": now_iso()}
    )
    qp["last_duration_sec"] = duration
    if correct:
        qp["solved"] = True
        best = qp.get("best_duration_sec") or 0
        qp["best_duration_sec"] = duration if best <= 0 else min(best, duration)
    if persist:
        save_progress(progress)
    return qp


def update_settings(progress: dict[str, Any], **changes: Any) -> dict[str, Any]:
    """Apply settings changes and persist; returns the updated settings dict."""
    progress.setdefault("settings", dict(DEFAULT_SETTINGS)).update(changes)
    save_progress(progress)
    return progress["settings"]


def export_bytes() -> bytes:
    """Return the progress file contents for ``st.download_button``."""
    return json.dumps(load_progress(), indent=2).encode("utf-8")


def import_bytes(raw: bytes) -> dict[str, Any]:
    """Overwrite the progress file from uploaded bytes; returns the new data."""
    data = json.loads(raw.decode("utf-8"))
    save_progress(data)
    return data
