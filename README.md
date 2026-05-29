# Exam P Trainer

A personal, laptop-only **Streamlit** study app for the SOA **Exam P (Probability)**
sample questions. Browse all ~662 official sample questions, hide/reveal the
multiple-choice options, attempt them under a timer, check against the official
solutions, track per-question timing with a colour indicator, study by topic, see a
completion roadmap, and generate custom timed practice exams. Progress is saved to a
local JSON file so you can stop and resume.

> ⚠️ **The SOA questions are copyright the Society of Actuaries and are never committed
> to this repository.** This repo ships *code + pipeline only*. You download the two
> official PDFs yourself and generate the data locally; `pdfs/` and `data/` are
> git-ignored.

## What you get
- **Questions** — filter by category / status / number, then open a question, reveal
  options, answer under a live timer, check against the official solution, and see a
  ⭐/🟢/🔴 timing indicator.
- **Roadmap** — per-category completion bars and overall progress, with a jump into a
  filtered question list.
- **Exam** — build a timed, randomized practice exam with a per-question countdown,
  then get a score, per-category breakdown, and a missed-questions review list.
- **Settings** — timing thresholds, plus export / import / reset of your progress.

## Prerequisites
- **Python 3.11+**
- The two official SOA Exam P sample PDFs (see below). The app does not ship them.

## Setup

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt
```

## Add the SOA PDFs (you provide these)

Download the two official sample documents from the SOA website and place them in a
`pdfs/` folder in the project root, named exactly:

```
pdfs/
├── edu-exam-p-sample-quest.pdf     # sample questions
└── edu-exam-p-sample-sol.pdf       # sample solutions
```

These files stay on your machine — `pdfs/` is git-ignored and must never be committed.

## Build the data

```bash
python -m pipeline.build
```

This reads the two PDFs and writes everything the app needs into `data/` (also
git-ignored): `questions.json` plus cropped stem / options / solution images. It is
idempotent — re-run any time to rebuild cleanly. It prints a report (questions,
images, answers, category counts).

Optional, better category labels (requires an Anthropic API key):

```bash
export ANTHROPIC_API_KEY=sk-ant-...
python -m pipeline.build --llm        # writes categories_review.csv for hand-edits
```

The default categorisation is a transparent keyword heuristic; categories are
display-only (used by the Roadmap) and never affect answers.

## Run the app

```bash
streamlit run app.py
```

Then open the local URL Streamlit prints (usually http://localhost:8501).

## How it works (brief)
- **Math is images, not text.** Stems, option blocks, and solutions are cropped PNGs
  rendered with `st.image`; only the question number and answer letter are parsed as
  text. The answer letter comes from the solutions PDF via `N. Solution: X`.
- **Persistence** is a single local file, `data/progress.json` — attempts, timings,
  settings, and exam history. Export/import in Settings is just a copy/replace of this
  file.

## Project layout

```
.
├── app.py                 # entry point: st.navigation + shared session init
├── pipeline/              # PDF -> data (answers, extract/crop, categorize, build)
├── trainer/               # storage, categories, indicators, timer, nav
├── views/                 # home, question, roadmap, exam, settings
├── pdfs/                  # (git-ignored) you drop the two SOA PDFs here
└── data/                  # (git-ignored, generated) questions.json + images + progress.json
```

## Reminder on copyright
Never commit `pdfs/` or `data/`. If you ever find SOA PDFs, generated JSON, or images
tracked in git, fix `.gitignore` and untrack them. The repository is meant to contain
only the application code and the pipeline that produces the data locally.
