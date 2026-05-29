"""Exam: configure, run (timed, sequential), and score a practice exam.

State lives in ``st.session_state.exam`` and moves through three phases:

    config   -> pick count / seconds-per-question / categories / randomize
    running  -> one question at a time with a per-question countdown that
                auto-advances at 0 (manual Submit also advances)
    results  -> score %, total time, per-category breakdown, missed list

Each finished exam is appended to ``progress["exams"]`` and persisted once.
"""

from __future__ import annotations

import random
import time
import uuid
from collections import defaultdict

import pandas as pd
import streamlit as st

from trainer import categories, nav, storage, timer

_LETTERS = ["A", "B", "C", "D", "E"]
_DEFAULT_PER_Q_SEC = 360


# --- Phase helpers ----------------------------------------------------------
def _exam() -> dict:
    return st.session_state.exam


def _record_for(qid: int) -> dict:
    return next(q for q in st.session_state.questions if q["id"] == qid)


def _qstart_key(exam: dict, i: int) -> str:
    return f"exam_qstart_{exam['run']}_{i}"


def _ans_key(exam: dict, i: int) -> str:
    return f"exam_ans_{exam['run']}_{i}"


def _start_exam(qids: list[int], per_q_sec: int, cats: list[str], randomize: bool) -> None:
    run = st.session_state.get("exam_run", 0) + 1
    st.session_state.exam_run = run
    st.session_state.exam = {
        "id": uuid.uuid4().hex[:8],
        "ts": storage.now_iso(),
        "run": run,
        "phase": "running",
        "config": {
            "count": len(qids),
            "per_question_sec": per_q_sec,
            "categories": cats,
            "randomize": randomize,
        },
        "qids": qids,
        "idx": 0,
        "results": [],
        "saved": False,
    }


def _submit(exam: dict, i: int, selected: str | None) -> None:
    """Record the answer for question ``i`` and advance (or finish)."""
    rec = _record_for(exam["qids"][i])
    start = st.session_state.get(_qstart_key(exam, i), time.time())
    per_q = exam["config"]["per_question_sec"]
    duration = int(min(per_q, time.time() - start))
    exam["results"].append(
        {
            "id": rec["id"],
            "selected": selected,
            "correct": selected == rec["answer"],
            "duration_sec": duration,
        }
    )
    exam["idx"] += 1
    if exam["idx"] >= len(exam["qids"]):
        _finish(exam)
    st.rerun(scope="app")


def _finish(exam: dict) -> None:
    """Fill in any unanswered questions, score, persist, and show results."""
    answered = {r["id"] for r in exam["results"]}
    for qid in exam["qids"]:
        if qid not in answered:
            exam["results"].append({"id": qid, "selected": None, "correct": False, "duration_sec": 0})

    total = len(exam["qids"])
    correct = sum(1 for r in exam["results"] if r["correct"])
    exam["score_pct"] = round(100 * correct / total, 1) if total else 0.0
    exam["total_sec"] = sum(r["duration_sec"] for r in exam["results"])
    exam["phase"] = "results"

    if not exam["saved"]:
        progress = st.session_state.progress
        progress.setdefault("exams", []).append(
            {
                "id": exam["id"],
                "ts": exam["ts"],
                "config": exam["config"],
                "results": exam["results"],
                "score_pct": exam["score_pct"],
                "total_sec": exam["total_sec"],
            }
        )
        storage.save_progress(progress)
        exam["saved"] = True


# --- Countdown fragment -----------------------------------------------------
@st.fragment(run_every="1s")
def _countdown() -> None:
    exam = st.session_state.get("exam")
    if not exam or exam["phase"] != "running":
        return
    i = exam["idx"]
    start = st.session_state.get(_qstart_key(exam, i))
    if start is None:
        return
    remaining = exam["config"]["per_question_sec"] - (time.time() - start)
    if remaining <= 0:
        _submit(exam, i, st.session_state.get(_ans_key(exam, i)))
        return
    st.metric("⏱️ Time left", timer.format_mmss(remaining))


# --- Phase views ------------------------------------------------------------
def _render_config() -> None:
    questions = st.session_state.questions
    st.title("📝 Practice Exam")
    st.write("Configure a timed, multiple-choice practice exam.")

    cat_keys = categories.keys()
    chosen = st.multiselect(
        "Categories (leave empty for all)",
        cat_keys,
        format_func=categories.label,
    )
    pool = [q["id"] for q in questions if not chosen or q["category"] in chosen]

    c1, c2 = st.columns(2)
    with c1:
        count = st.number_input(
            "Number of questions", min_value=1, max_value=len(pool) or 1,
            value=min(30, len(pool)) or 1, step=1,
        )
    with c2:
        per_q_sec = st.number_input(
            "Seconds per question", min_value=30, max_value=3600,
            value=_DEFAULT_PER_Q_SEC, step=30,
        )
    randomize = st.checkbox("Randomize question order", value=True)

    st.caption(f"{len(pool)} questions available with the current category filter.")
    if st.button("Start Exam", type="primary", disabled=not pool):
        selected_pool = list(pool)
        if randomize:
            random.shuffle(selected_pool)
        qids = selected_pool[: int(count)]
        if not randomize:
            qids = sorted(qids)
        _start_exam(qids, int(per_q_sec), chosen, randomize)
        st.rerun(scope="app")

    _render_history()


def _render_history() -> None:
    exams = st.session_state.progress.get("exams", [])
    if not exams:
        return
    st.divider()
    st.subheader("Past exams")
    rows = [
        {
            "Date": e["ts"][:16].replace("T", " "),
            "Questions": e["config"]["count"],
            "Score": f"{e['score_pct']:.0f}%",
            "Time": timer.format_mmss(e["total_sec"]),
        }
        for e in reversed(exams)
    ]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def _render_running() -> None:
    exam = _exam()
    i = exam["idx"]
    n = len(exam["qids"])
    qid = exam["qids"][i]
    rec = _record_for(qid)

    st.session_state.setdefault(_qstart_key(exam, i), time.time())

    top_l, top_r = st.columns([3, 1])
    with top_l:
        st.title(f"Exam · Question {i + 1} of {n}")
        st.progress(i / n)
    with top_r:
        _countdown()

    st.image(rec["stem_img"], width="stretch")
    if rec.get("options_img"):
        st.image(rec["options_img"], width="stretch")

    selected = st.radio("Your answer", _LETTERS, index=None, horizontal=True, key=_ans_key(exam, i))

    b1, b2 = st.columns([1, 1])
    with b1:
        label = "Submit & Finish" if i == n - 1 else "Submit & Next →"
        if st.button(label, type="primary"):
            _submit(exam, i, selected)
    with b2:
        if st.button("End exam now"):
            _finish(exam)
            st.rerun(scope="app")


def _render_results() -> None:
    exam = _exam()
    results = exam["results"]
    by_id = {r["id"]: r for r in results}
    total = len(exam["qids"])
    correct = sum(1 for r in results if r["correct"])

    st.title("📝 Exam Results")
    m1, m2, m3 = st.columns(3)
    m1.metric("Score", f"{exam['score_pct']:.0f}%")
    m2.metric("Correct", f"{correct} / {total}")
    m3.metric("Total time", timer.format_mmss(exam["total_sec"]))

    # Per-category breakdown.
    cat_correct: dict[str, int] = defaultdict(int)
    cat_total: dict[str, int] = defaultdict(int)
    for qid in exam["qids"]:
        cat = _record_for(qid)["category"]
        cat_total[cat] += 1
        if by_id[qid]["correct"]:
            cat_correct[cat] += 1
    st.subheader("By category")
    breakdown = [
        {"Category": categories.label(k), "Correct": f"{cat_correct[k]} / {cat_total[k]}"}
        for k in categories.keys()
        if cat_total[k]
    ]
    st.dataframe(pd.DataFrame(breakdown), hide_index=True, width="stretch")

    # Missed questions with review links.
    missed = [qid for qid in exam["qids"] if not by_id[qid]["correct"]]
    st.subheader(f"Missed questions ({len(missed)})")
    if not missed:
        st.success("Perfect score — nothing missed! 🎉")
    for qid in missed:
        r = by_id[qid]
        chose = r["selected"] or "—"
        ans = _record_for(qid)["answer"]
        cols = st.columns([3, 1])
        cols[0].write(f"**Q{qid}** · you chose **{chose}**, answer **{ans}**")
        if cols[1].button("Review", key=f"review_{qid}", width="stretch"):
            nav.open_question(qid)

    st.divider()
    if st.button("New Exam", type="primary"):
        st.session_state.pop("exam", None)
        st.rerun(scope="app")


def render() -> None:
    if not st.session_state.questions:
        st.title("📝 Practice Exam")
        st.warning("No questions loaded. Run `python -m pipeline.build` first.")
        return

    exam = st.session_state.get("exam")
    phase = exam["phase"] if exam else "config"
    if phase == "running":
        _render_running()
    elif phase == "results":
        _render_results()
    else:
        _render_config()
