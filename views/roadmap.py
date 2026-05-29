"""Roadmap: per-category completion, with a jump into a filtered Home.

For each category we show solved / total as a progress bar plus how many were
attempted-but-not-yet-solved and how many are untouched. A "Study these" button
presets the Home category filter and navigates there.
"""

from __future__ import annotations

from dataclasses import dataclass

import streamlit as st

from trainer import categories, indicators, nav, storage


@dataclass
class CategoryStats:
    total: int = 0
    solved: int = 0
    attempted: int = 0  # attempted but not yet solved
    unstarted: int = 0

    @property
    def fraction(self) -> float:
        return self.solved / self.total if self.total else 0.0


def _gather() -> dict[str, CategoryStats]:
    """Tally solve status per category from current progress."""
    progress = st.session_state.progress
    stats = {key: CategoryStats() for key in categories.keys()}
    for q in st.session_state.questions:
        bucket = stats.setdefault(q["category"], CategoryStats())
        bucket.total += 1
        state = indicators.status(storage.question_progress(progress, q["id"]))
        if state == "solved":
            bucket.solved += 1
        elif state == "attempted":
            bucket.attempted += 1
        else:
            bucket.unstarted += 1
    return stats


def render() -> None:
    st.title("🗺️ Roadmap")

    if not st.session_state.questions:
        st.warning("No questions loaded. Run `python -m pipeline.build` first.")
        return

    stats = _gather()
    total = sum(s.total for s in stats.values())
    solved = sum(s.solved for s in stats.values())
    attempted = sum(s.attempted for s in stats.values())

    # --- Overall -----------------------------------------------------------
    m1, m2, m3 = st.columns(3)
    m1.metric("Solved", f"{solved} / {total}")
    m2.metric("In progress", attempted)
    m3.metric("Complete", f"{(solved / total * 100) if total else 0:.0f}%")
    st.progress(solved / total if total else 0.0)
    st.divider()

    # --- Per category ------------------------------------------------------
    for key in categories.keys():
        s = stats[key]
        bar_col, btn_col = st.columns([5, 1])
        with bar_col:
            st.markdown(f"**{categories.label(key)}**")
            st.progress(s.fraction, text=f"{s.solved} / {s.total} solved")
            st.caption(f"🟡 {s.attempted} attempted (unsolved)  ·  ⚪ {s.unstarted} not started")
        with btn_col:
            st.write("")  # nudge the button down to align with the bar
            if st.button("Study these →", key=f"go_{key}", width="stretch"):
                st.session_state.preset_category = key
                nav.go("home")
