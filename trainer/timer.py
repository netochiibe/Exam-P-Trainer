"""Per-question timing helpers.

Streamlit reruns the whole script on every interaction, so elapsed time is
always derived from a stored start timestamp — never from a counter that the
UI increments. The optional live clock is purely cosmetic: accuracy comes from
the timestamp diff captured when the user checks their answer.
"""

from __future__ import annotations

import time

import streamlit as st


def _key(qid: int) -> str:
    return f"timer_start_{qid}"


def start(qid: int, restart: bool = False) -> None:
    """Begin timing a question. No-op if already running unless ``restart``."""
    key = _key(qid)
    if restart or key not in st.session_state:
        st.session_state[key] = time.time()


def elapsed(qid: int) -> float:
    """Seconds since the timer for ``qid`` started (0 if never started)."""
    start_ts = st.session_state.get(_key(qid))
    return time.time() - start_ts if start_ts else 0.0


def stop(qid: int) -> float:
    """Return elapsed seconds and clear the stored start timestamp."""
    secs = elapsed(qid)
    st.session_state.pop(_key(qid), None)
    return secs


def clear(qid: int) -> None:
    """Forget any running timer for ``qid``."""
    st.session_state.pop(_key(qid), None)


def format_mmss(seconds: float) -> str:
    """Format a duration as ``M:SS`` (e.g. 125 -> ``2:05``)."""
    total = int(seconds)
    minutes, secs = divmod(total, 60)
    return f"{minutes}:{secs:02d}"


@st.fragment(run_every="1s")
def _live_clock(qid: int, prefix: str) -> None:
    st.markdown(f"### {prefix}{format_mmss(elapsed(qid))}")


def render_live_clock(qid: int, prefix: str = "⏱️ ") -> None:
    """Draw a once-per-second ticking clock for the running question timer."""
    _live_clock(qid, prefix)
