"""Home: filter the ~662 questions, then pick one from a selectable table.

Filtering happens first (it scales better than rendering 662 widgets), then a
single ``st.dataframe`` shows id / category / indicator / status. Selecting a
row opens that question. The filtered, ordered id list is stashed in session
state so the Question view's "Next" can follow the same order.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from trainer import categories, indicators, nav, storage

_STATUS_LABELS = {"all": "All", "unsolved": "Unsolved", "attempted": "Attempted", "solved": "Solved"}


def render() -> None:
    questions = st.session_state.questions
    progress = st.session_state.progress
    settings = progress["settings"]

    st.title("📚 Questions")

    if not questions:
        st.warning(
            "No questions loaded. Run the pipeline first:\n\n"
            "```\npython -m pipeline.build\n```"
        )
        return

    # --- Filters -----------------------------------------------------------
    cat_options = ["all"] + categories.keys()
    preset = st.session_state.pop("preset_category", None)
    cat_index = cat_options.index(preset) if preset in cat_options else 0

    c1, c2, c3 = st.columns([2, 2, 2])
    with c1:
        category = st.selectbox(
            "Category",
            cat_options,
            index=cat_index,
            format_func=lambda k: "All categories" if k == "all" else categories.label(k),
        )
    with c2:
        status_filter = st.selectbox(
            "Status",
            list(_STATUS_LABELS),
            format_func=lambda k: _STATUS_LABELS[k],
        )
    with c3:
        search = st.text_input("Search by number", placeholder="e.g. 142").strip()

    default_show = st.checkbox(
        "Show options by default in the Question view",
        value=settings["default_show_options"],
        help="Sets the starting state of the See Options toggle.",
    )
    if default_show != settings["default_show_options"]:
        storage.update_settings(progress, default_show_options=default_show)

    # --- Apply filters -----------------------------------------------------
    rows = []
    for q in questions:
        if category != "all" and q["category"] != category:
            continue
        qp = storage.question_progress(progress, q["id"])
        if status_filter != "all" and indicators.status(qp) != status_filter:
            continue
        if search and search not in str(q["id"]):
            continue
        rows.append(
            {
                "ID": q["id"],
                "Category": categories.label(q["category"]),
                "Indicator": indicators.indicator(qp, settings),
                "Status": _STATUS_LABELS[indicators.status(qp)],
            }
        )

    # Remember the filtered order for the Question view's Next/Prev.
    st.session_state.filtered_ids = [r["ID"] for r in rows]

    st.caption(f"{len(rows)} of {len(questions)} questions")
    if not rows:
        st.info("No questions match these filters.")
        return

    df = pd.DataFrame(rows)
    event = st.dataframe(
        df,
        hide_index=True,
        width="stretch",
        on_select="rerun",
        selection_mode="single-row",
        key=f"qtable_{st.session_state.qtable_nonce}",
        column_config={
            "ID": st.column_config.NumberColumn(width="small"),
            "Indicator": st.column_config.TextColumn(width="small"),
            "Status": st.column_config.TextColumn(width="small"),
        },
    )

    selected = event.selection.rows
    if selected:
        nav.open_question(int(df.iloc[selected[0]]["ID"]))
