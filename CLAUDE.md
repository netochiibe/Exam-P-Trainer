# CLAUDE.md — Exam P Trainer (Streamlit)

Project context and working rules for Claude Code. Read this before every task.

## What this is
A personal, **laptop-only** study app for the SOA **Exam P (Probability)** sample questions,
built in **Streamlit (pure Python)**. It lets the user browse all ~662 official sample
questions, hide/reveal the multiple-choice options, attempt them under a timer, check answers
against the official solutions, track per-question timing with a color indicator, study by
topic, see a completion roadmap, and generate custom timed practice exams. Progress persists
to a local JSON file so the user can stop and resume.

A small **Python pipeline** turns the two official SOA PDFs into the data the app consumes.
Everything is one Python project — no JavaScript, no npm, no backend service.

## Hard constraints (do not violate)

1. **Never commit the SOA content.** The questions are copyright Society of Actuaries.
   `pdfs/`, generated `data/` (questions.json, progress.json, images) are git-ignored and must
   stay that way. The repo ships *code + pipeline only*. If you ever see PDFs, JSON, or images
   tracked in git, fix `.gitignore` and untrack them.

2. **Math is rendered as images, not text.** Question stems, option blocks, and solutions are
   cropped PNGs produced by the pipeline and shown with `st.image`. Do NOT parse or re-typeset
   the math as text — it garbles. The only text parsed from the PDFs is the question number and
   the answer letter.

3. **Answer letter comes from the solutions PDF**, via regex `^\s*(\d+)\.\s*Solution:\s*([A-E])`.
   It is reliable. Use it. Do not infer answers any other way.

4. **Persistence is a local JSON file**, `data/progress.json` (git-ignored). No databases unless
   a feature truly needs one (it does not). Session state holds the live UI state; the JSON file
   holds anything that must survive an app restart. Provide export/import = copy/replace this file.

5. **Build incrementally and stop for review between phases** (see kickoff prompt). Do not
   one-shot all features in a single pass.

## Tech stack
- **App:** Streamlit (current version). Multipage via `st.navigation` + `st.Page`.
- **Pipeline:** Python 3.11+. `pdfplumber` (word positions for cropping), `PyMuPDF`/`fitz`
  (rasterize + crop), `pillow`. Optional `anthropic` for LLM categorization.
- **Run:** `streamlit run app.py`. Laptop only — do not add mobile/responsive concerns.

## Repository layout
```
exam-p-trainer/
├── CLAUDE.md
├── README.md                 # setup + run instructions
├── requirements.txt          # streamlit, pdfplumber, pymupdf, pillow, anthropic
├── .gitignore                # MUST ignore pdfs/, data/, .venv/, __pycache__/
├── pdfs/                     # (git-ignored) user drops the two SOA PDFs here
│   ├── edu-exam-p-sample-quest.pdf
│   └── edu-exam-p-sample-sol.pdf
├── pipeline/
│   ├── build.py              # orchestrator: run all, write questions.json + images
│   ├── extract.py            # find stem/options/solution regions, crop to PNG
│   ├── answers.py            # parse "N. Solution: X" -> {number: letter}
│   └── categorize.py         # assign category; heuristic (default) or --llm
├── data/                     # (git-ignored, generated)
│   ├── questions.json
│   ├── progress.json         # user progress (created at runtime)
│   └── images/{stems,options,solutions}/NNN.png
├── app.py                    # entry point: st.navigation + shared init
├── trainer/
│   ├── __init__.py
│   ├── storage.py            # load questions; read/write/export/import progress.json
│   ├── categories.py         # the fixed taxonomy
│   ├── indicators.py         # duration -> gold/green/red using settings thresholds
│   └── timer.py              # start-timestamp + elapsed helpers; fragment clock
└── views/
    ├── __init__.py
    ├── home.py               # question list, filters, indicators, options toggle
    ├── question.py           # one question: stem, reveal options, pick, check, solution, next
    ├── roadmap.py            # per-category completion progress
    ├── exam.py               # configure + run + score a custom timed exam
    └── settings.py           # defaults + export/import + reset
```

## Data model — `data/questions.json`
Array of objects, one per question:
```json
{
  "id": 1,
  "category": "general_probability",
  "stem_img": "data/images/stems/001.png",
  "options_img": "data/images/options/001.png",
  "solution_img": "data/images/solutions/001.png",
  "answer": "D"
}
```
`id` matches the SOA question number; gaps are fine (skipped numbers just don't appear).

## Category taxonomy — `trainer/categories.py`
Six core groups + one catch-all. Keys are stable; labels are display-only.
```
general_probability      "General Probability"          # sets, Venn, conditional, Bayes, independence
univariate_distributions "Univariate Distributions"     # named discrete/continuous dists, pmf/pdf/cdf
moments_transformations  "Moments, MGFs & Transforms"   # E[X], Var, MGFs, functions of a r.v., percentiles
insurance_payments       "Insurance & Expected Payments"# deductibles, limits, coinsurance, E[payment]
multivariate             "Joint & Multivariate"         # joint/marginal/conditional, covariance
normal_approximation     "Normal Approximation (CLT)"   # sums, sample means, approximation
order_stats_other        "Order Statistics & Other"     # catch-all
```

## Persistence schema — `data/progress.json`
```json
{
  "settings": {
    "default_show_options": false,
    "target_minutes": 6,
    "gold_max_min": 3,
    "green_max_min": 6
  },
  "progress": {
    "<id>": {
      "attempts": [{"duration_sec": 0, "selected": "A", "correct": true, "ts": "..."}],
      "last_duration_sec": 0,
      "best_duration_sec": 0,
      "solved": false
    }
  },
  "exams": [
    {"id": "...", "ts": "...",
     "config": {"count": 30, "per_question_sec": 360, "categories": [], "randomize": true},
     "results": [{"id": 1, "selected": "A", "correct": true, "duration_sec": 120}],
     "score_pct": 0.0, "total_sec": 0}
  ]
}
```
All reads/writes go through `trainer/storage.py`. Load once into `st.session_state`; persist to
disk on any mutation (attempt recorded, settings changed, exam finished). Export = return the
file bytes for `st.download_button`; import = overwrite the file from an `st.file_uploader`.

## Indicator rules (`trainer/indicators.py`)
Based on the **last** attempt's `duration_sec`, using settings thresholds (contiguous, no gaps):
- no attempts -> neutral ⚪
- `last_duration_sec <= gold_max_min*60` -> ⭐
- `<= green_max_min*60` -> 🟢
- otherwise -> 🔴
Optionally suffix a small ✓/✗ for whether the last answer was correct.

## Timer rules (`trainer/timer.py`)
Streamlit reruns the whole script per interaction, so:
- On opening a Question, store `start_ts = time.time()` in `st.session_state` (keyed by qid).
- On **Check Answer**, `duration_sec = time.time() - start_ts`; save it with the attempt.
- A live ticking clock is OPTIONAL: use `st.fragment(run_every="1s")` to redraw just the timer.
  Accuracy never depends on the live display — it's always the timestamp diff that's recorded.
- Exam mode: per-question countdown from `config.per_question_sec` via a `run_every="1s"` fragment;
  auto-advance (and record actual time used) when it hits 0, or on manual submit.

## Behavior rules
- **Options hidden by default**, governed by `settings.default_show_options`. Each Question has a
  "See Options" toggle overriding per-question for the session. Options are an image; the user
  reads it and picks a letter A–E via radio/buttons.
- **Check Answer** records the attempt, then reveals correct/incorrect + the solution image; only
  then emphasize **Next**.
- **Home list** scales to ~662 rows: filter first (category + solved/attempted/unsolved + search
  by number), then show a selectable `st.dataframe` (id, category, indicator, status). Selecting a
  row sets `st.session_state.current_qid` and `st.switch_page` to the Question view.
- **Roadmap**: per-category solved/total bars + attempted-but-wrong + overall %; jump into a
  filtered Home.
- **Exam generator**: pick count, seconds/question (default 360), optional category filter,
  randomize; run sequentially with countdown; results screen (score %, total time, per-category
  breakdown, missed list with review links); append to `exams` history.

## Pipeline rules (`pipeline/`)
- `build.py` is idempotent: reads `pdfs/`, writes `data/`. Re-running overwrites cleanly.
- Crop with pdfplumber word boxes: stem = top-of-`N.` -> top-of-`(A)`; options = `(A)` ->
  top-of next question; solution = `N. Solution:` -> next `M. Solution:`. Rasterize/crop with PyMuPDF.
- `categorize.py` default = keyword heuristics over rough extracted stem text; `--llm` uses the
  Anthropic API to classify into the taxonomy and writes `categories_review.csv` for manual fixes.
- Tolerate variable whitespace and page-break form-feeds in regexes.

## Coding conventions
- Idiomatic modern Streamlit; cache data loads with `st.cache_data` where sensible.
- Small, single-purpose functions; modules named for their role. No leftover TODOs in commits.
- After each phase, run `streamlit run app.py`, confirm it launches, and summarize changes.
