"""Pipeline orchestrator: ``pdfs/`` -> ``data/questions.json`` + images.

Idempotent: re-running clears and regenerates ``data/images/`` and rewrites
``questions.json``. Never touches ``progress.json``.

Usage::

    python -m pipeline.build            # keyword heuristic categorisation
    python -m pipeline.build --llm      # Anthropic-based categorisation
"""

from __future__ import annotations

import argparse
import json
import shutil
from collections import Counter
from pathlib import Path

from pipeline import answers as answers_mod
from pipeline import categorize as categorize_mod
from pipeline import extract as extract_mod
from trainer.categories import CATEGORIES

QUEST_PDF = Path("pdfs/edu-exam-p-sample-quest.pdf")
SOL_PDF = Path("pdfs/edu-exam-p-sample-sol.pdf")

DATA_DIR = Path("data")
IMAGES_DIR = DATA_DIR / "images"
STEMS_DIR = IMAGES_DIR / "stems"
OPTIONS_DIR = IMAGES_DIR / "options"
SOLUTIONS_DIR = IMAGES_DIR / "solutions"
QUESTIONS_JSON = DATA_DIR / "questions.json"
REVIEW_CSV = Path("categories_review.csv")


def _reset_image_dirs() -> None:
    """Clear and recreate the image output directories for a clean rebuild."""
    if IMAGES_DIR.exists():
        shutil.rmtree(IMAGES_DIR)
    for d in (STEMS_DIR, OPTIONS_DIR, SOLUTIONS_DIR):
        d.mkdir(parents=True, exist_ok=True)


def build(use_llm: bool = False) -> None:
    for pdf in (QUEST_PDF, SOL_PDF):
        if not pdf.exists():
            raise SystemExit(f"Missing required PDF: {pdf} (drop the SOA PDFs into pdfs/)")

    print("Clearing image directories...")
    _reset_image_dirs()

    print("Parsing answers from solutions PDF...")
    answers = answers_mod.parse_answers(SOL_PDF)
    print(f"  {len(answers)} answers parsed (numbers {min(answers)}..{max(answers)}).")

    print("Extracting question stem/option images...")
    questions, crop_failures = extract_mod.extract_questions(QUEST_PDF, STEMS_DIR, OPTIONS_DIR)
    print(f"  {len(questions)} questions detected.")

    print("Extracting solution images...")
    solution_imgs = extract_mod.extract_solutions(SOL_PDF, SOLUTIONS_DIR)
    print(f"  {len(solution_imgs)} solution images cropped.")

    print(f"Categorising ({'LLM' if use_llm else 'heuristic'})...")
    stems = {q.number: q.stem_text for q in questions}
    categories = categorize_mod.categorize(stems, use_llm=use_llm, review_path=REVIEW_CSV)

    # Assemble records. Keep questions that have an answer (every real question
    # has a solution); a question without one is reported, not silently dropped.
    records = []
    no_answer: list[int] = []
    no_solution_img: list[int] = []
    for q in questions:
        if q.number not in answers:
            no_answer.append(q.number)
            continue
        if q.number not in solution_imgs:
            no_solution_img.append(q.number)
        records.append(
            {
                "id": q.number,
                "category": categories.get(q.number) or categorize_mod.DEFAULT_CATEGORY,
                "stem_img": q.stem_img,
                "options_img": q.options_img,
                "solution_img": solution_imgs.get(q.number),
                "answer": answers[q.number],
            }
        )
    records.sort(key=lambda r: r["id"])

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with QUESTIONS_JSON.open("w", encoding="utf-8") as fh:
        json.dump(records, fh, indent=2)

    _report(records, crop_failures, no_answer, no_solution_img)


def _report(records, crop_failures, no_answer, no_solution_img) -> None:
    print("\n" + "=" * 56)
    print("BUILD REPORT")
    print("=" * 56)
    print(f"Questions written to questions.json : {len(records)}")
    print(f"  with stem image                   : {sum(bool(r['stem_img']) for r in records)}")
    print(f"  with options image                : {sum(bool(r['options_img']) for r in records)}")
    print(f"  with solution image               : {sum(bool(r['solution_img']) for r in records)}")
    print(f"  with answer letter                : {sum(bool(r['answer']) for r in records)}")

    print("\nCategory counts:")
    counts = Counter(r["category"] for r in records)
    for key, label in CATEGORIES.items():
        print(f"  {label:<32} {counts.get(key, 0)}")

    if crop_failures:
        print(f"\nIDs with no options block / crop issue ({len(crop_failures)}): {crop_failures}")
    if no_answer:
        print(f"Detected questions with no parsed answer ({len(no_answer)}): {no_answer}")
    if no_solution_img:
        print(f"Questions missing a solution image ({len(no_solution_img)}): {no_solution_img}")
    print("=" * 56)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build Exam P Trainer data from the SOA PDFs.")
    parser.add_argument("--llm", action="store_true", help="categorise with the Anthropic API")
    args = parser.parse_args()
    build(use_llm=args.llm)
