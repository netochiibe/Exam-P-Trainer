"""Settings: edit defaults & thresholds, export/import progress, reset.

Progress lives in a single local JSON file, so export is just that file's
bytes and import overwrites it. Indicator thresholds must stay contiguous
(gold ≤ green) or the colour bands would overlap.
"""

from __future__ import annotations

import json

import streamlit as st

from trainer import storage


def render() -> None:
    progress = st.session_state.progress
    settings = progress["settings"]

    st.title("⚙️ Settings")

    # --- Defaults & thresholds --------------------------------------------
    st.subheader("Defaults & timing thresholds")
    with st.form("settings_form"):
        show = st.checkbox("Show options by default", value=settings["default_show_options"])
        target = st.number_input(
            "Target minutes per question", min_value=1, max_value=60,
            value=int(settings["target_minutes"]),
        )
        gold = st.number_input(
            "⭐ Gold: solved within (minutes)", min_value=1, max_value=60,
            value=int(settings["gold_max_min"]),
        )
        green = st.number_input(
            "🟢 Green: solved within (minutes)", min_value=1, max_value=60,
            value=int(settings["green_max_min"]),
        )
        st.caption("Slower than the green threshold shows 🔴. Gold must be ≤ green.")
        submitted = st.form_submit_button("Save settings", type="primary")

    if submitted:
        if gold > green:
            st.error("Gold threshold must be less than or equal to the green threshold.")
        else:
            storage.update_settings(
                progress,
                default_show_options=bool(show),
                target_minutes=int(target),
                gold_max_min=int(gold),
                green_max_min=int(green),
            )
            st.success("Settings saved.")

    st.divider()

    # --- Export / Import ---------------------------------------------------
    st.subheader("Backup & restore")
    col_export, col_import = st.columns(2)
    with col_export:
        st.download_button(
            "⬇️ Export progress",
            data=json.dumps(progress, indent=2).encode("utf-8"),
            file_name="progress.json",
            mime="application/json",
            width="stretch",
        )
    with col_import:
        uploaded = st.file_uploader("Import progress (.json)", type="json")
        if uploaded is not None and st.button("⬆️ Import & overwrite", width="stretch"):
            try:
                data = storage.import_bytes(uploaded.getvalue())
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                st.error(f"Could not read that file: {exc}")
            else:
                st.session_state.progress = storage.load_progress()
                st.success("Progress imported.")
                st.rerun()

    st.divider()

    # --- Reset -------------------------------------------------------------
    st.subheader("Reset")
    st.write("Wipe all attempts, exams, and settings back to defaults. This cannot be undone.")
    confirm = st.checkbox("Yes, I want to erase all my progress")
    if st.button("Reset everything", type="primary", disabled=not confirm):
        st.session_state.progress = storage.reset_progress()
        st.success("Progress reset to defaults.")
        st.rerun()
