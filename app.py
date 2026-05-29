"""Exam P Trainer — Streamlit entry point.

Sets up multipage navigation and loads questions + progress into session state
exactly once per session. Individual views live in ``views/`` and are rendered
through thin page wrappers below.
"""

import streamlit as st

from trainer import nav, storage
from views import exam, home, question, roadmap, settings

st.set_page_config(page_title="Exam P Trainer", page_icon="📚", layout="wide")


def _init_session() -> None:
    """Load shared state once. Questions are cached; progress lives in session."""
    if "questions" not in st.session_state:
        st.session_state.questions = storage.load_questions()
    if "progress" not in st.session_state:
        st.session_state.progress = storage.load_progress()
    st.session_state.setdefault("current_qid", None)
    st.session_state.setdefault("qtable_nonce", 0)
    st.session_state.setdefault("filtered_ids", [])


# --- Page wrappers ----------------------------------------------------------
def page_home() -> None:
    home.render()


def page_question() -> None:
    question.render()


def page_roadmap() -> None:
    roadmap.render()


def page_exam() -> None:
    exam.render()


def page_settings() -> None:
    settings.render()


def main() -> None:
    _init_session()

    home_page = st.Page(page_home, title="Questions", icon="📚", default=True)
    question_page = st.Page(page_question, title="Question", icon="✏️", url_path="question")
    roadmap_page = st.Page(page_roadmap, title="Roadmap", icon="🗺️")
    exam_page = st.Page(page_exam, title="Exam", icon="📝")
    settings_page = st.Page(page_settings, title="Settings", icon="⚙️")

    # Register pages so views can navigate programmatically (rebuilt each run).
    nav.PAGES.update(
        home=home_page,
        question=question_page,
        roadmap=roadmap_page,
        exam=exam_page,
        settings=settings_page,
    )

    pages = [home_page, question_page, roadmap_page, exam_page, settings_page]
    st.navigation(pages).run()


if __name__ == "__main__":
    main()
