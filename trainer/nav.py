"""Tiny page registry so views can navigate without importing the entry script.

``app.py`` rebuilds ``PAGES`` every run (with the same ``st.Page`` objects it
hands to ``st.navigation``) before rendering, so ``st.switch_page`` always
receives a page registered in the current run.
"""

from __future__ import annotations

import streamlit as st

PAGES: dict[str, "st.Page"] = {}


def go(name: str) -> None:
    """Switch to a registered page by name."""
    st.switch_page(PAGES[name])


def open_question(qid: int) -> None:
    """Set the active question and switch to the Question page."""
    st.session_state.current_qid = qid
    go("question")


def back_to_list() -> None:
    """Return to Home, resetting the table so its selection doesn't re-fire."""
    st.session_state.qtable_nonce = st.session_state.get("qtable_nonce", 0) + 1
    go("home")
