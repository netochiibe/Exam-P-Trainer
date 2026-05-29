"""Question: stem, reveal options, pick a letter, check, solution, next.

The timer starts when the question opens and is read (timestamp diff) the moment
the user checks their answer. Per-question UI state is keyed by question id, so
moving to another question starts everything fresh without manual resets.
"""

from __future__ import annotations

import streamlit as st

from trainer import categories, indicators, nav, storage, timer

_LETTERS = ["A", "B", "C", "D", "E"]


def _ordered_ids(qid: int) -> list[int]:
    """The id list Next/Prev walk — the current Home filter, else all questions."""
    ids = st.session_state.get("filtered_ids") or []
    if qid in ids:
        return ids
    return [q["id"] for q in st.session_state.questions]


def render() -> None:
    qid = st.session_state.get("current_qid")
    questions = st.session_state.questions
    record = next((q for q in questions if q["id"] == qid), None)

    if record is None:
        st.title("Question")
        st.info("Pick a question from the list to get started.")
        if st.button("← Back to questions"):
            nav.back_to_list()
        return

    progress = st.session_state.progress
    settings = progress["settings"]
    checked_key = f"checked_{qid}"
    checked = st.session_state.get(checked_key)

    if checked is None:
        timer.start(qid)  # no-op if already running for this question

    # --- Header ------------------------------------------------------------
    qp = storage.question_progress(progress, qid)
    head_l, head_r = st.columns([4, 1])
    with head_l:
        st.title(f"Question {qid}")
        st.caption(f"{categories.label(record['category'])} · {indicators.indicator(qp, settings)}")
    with head_r:
        if st.button("← Back to list", width="stretch"):
            nav.back_to_list()

    # --- Stem --------------------------------------------------------------
    st.image(record["stem_img"], width="stretch")

    # --- Options (hidden until revealed) -----------------------------------
    show_options = st.toggle(
        "See Options",
        value=settings["default_show_options"],
        key=f"showopts_{qid}",
    )
    if show_options and record.get("options_img"):
        st.image(record["options_img"], width="stretch")

    st.divider()

    if checked is None:
        _render_attempt(qid, record, progress)
    else:
        _render_result(qid, record, checked)

    _render_nav(qid)


def _render_attempt(qid: int, record: dict, progress: dict) -> None:
    """Answer picker + live clock + Check Answer."""
    left, right = st.columns([3, 1])
    with left:
        selected = st.radio(
            "Your answer", _LETTERS, index=None, horizontal=True, key=f"ans_{qid}"
        )
    with right:
        timer.render_live_clock(qid)

    if st.button("Check Answer", type="primary", disabled=selected is None):
        duration = timer.stop(qid)
        correct = selected == record["answer"]
        storage.record_attempt(progress, qid, selected, correct, duration)
        st.session_state[f"checked_{qid}"] = {
            "selected": selected,
            "correct": correct,
            "duration": duration,
        }
        st.rerun()


def _render_result(qid: int, record: dict, checked: dict) -> None:
    """Reveal correctness + solution, with a Retry option."""
    answer = record["answer"]
    if checked["correct"]:
        st.success(f"✓ Correct — the answer is **{answer}**.")
    else:
        st.error(f"✗ Incorrect — you chose **{checked['selected']}**; the answer is **{answer}**.")
    st.caption(f"Time: {timer.format_mmss(checked['duration'])}")

    st.subheader("Solution")
    if record.get("solution_img"):
        st.image(record["solution_img"], width="stretch")
    else:
        st.info("No solution image available for this question.")

    if st.button("↻ Try again"):
        st.session_state.pop(f"checked_{qid}", None)
        st.session_state.pop(f"ans_{qid}", None)
        timer.start(qid, restart=True)
        st.rerun()


def _render_nav(qid: int) -> None:
    """Previous / Next within the current filter order."""
    ids = _ordered_ids(qid)
    idx = ids.index(qid) if qid in ids else 0
    st.divider()
    prev_col, mid, next_col = st.columns([1, 2, 1])
    with prev_col:
        if st.button("← Previous", disabled=idx <= 0, width="stretch"):
            st.session_state.current_qid = ids[idx - 1]
            st.rerun()
    with mid:
        st.caption(f"<center>{idx + 1} of {len(ids)}</center>", unsafe_allow_html=True)
    with next_col:
        if st.button("Next →", disabled=idx >= len(ids) - 1, width="stretch"):
            st.session_state.current_qid = ids[idx + 1]
            st.rerun()
