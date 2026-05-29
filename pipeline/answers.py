"""Parse ``{question_number: answer_letter}`` from the solutions PDF.

The only text we trust from the solutions PDF is the answer letter, read with
the reliable header regex ``N. Solution: X`` documented in CLAUDE.md. Everything
else (the worked solution) is handled as a cropped image elsewhere.
"""

from __future__ import annotations

import re
from pathlib import Path

import pdfplumber

# Anchored at line start; tolerant of leading/internal whitespace and the
# form-feed noise that page breaks introduce.
SOLUTION_RE = re.compile(r"^\s*(\d+)\.\s*Solution:\s*([A-E])", re.MULTILINE)


def parse_answers(sol_pdf: str | Path) -> dict[int, str]:
    """Return ``{question_number: letter}`` parsed from the solutions PDF."""
    answers: dict[int, str] = {}
    with pdfplumber.open(str(sol_pdf)) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            for m in SOLUTION_RE.finditer(text):
                answers[int(m.group(1))] = m.group(2)
    return answers


if __name__ == "__main__":
    ans = parse_answers("pdfs/edu-exam-p-sample-sol.pdf")
    print(f"Parsed {len(ans)} answers.")
    if ans:
        lo, hi = min(ans), max(ans)
        print(f"Question numbers span {lo}..{hi}.")
