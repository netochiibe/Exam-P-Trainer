"""Assign a taxonomy category to each question.

Default classifier is a transparent keyword heuristic over the rough stem text.
``--llm`` instead asks the Anthropic API to classify and writes
``categories_review.csv`` for manual correction. Heuristics are intentionally
imperfect — the roadmap is a study aid, not an exam, and the review CSV exists
so the user can fix outliers by hand.
"""

from __future__ import annotations

import csv
import os
import re
from pathlib import Path

from trainer.categories import CATEGORIES, DEFAULT_CATEGORY

# Weighted keyword cues per category, calibrated against the real stem text.
#
# Two hard-won lessons baked in here:
#  * The SOA stems are math-stripped, so distribution names given as formulas
#    (binomial, gamma, ...) rarely appear as words — the signal lives in named
#    dists (exponential/poisson/uniform) and descriptors (density function).
#  * Most questions are framed in an insurance *context* ("policy", "claim"),
#    which is NOT the same concept as the Insurance & Payments topic. Only
#    payment-modification words (deductible, coinsurance, limit) signal that.
#
# An unmatched stem falls back to General Probability — the base topic for a
# plain "calculate the probability" question — not the order-statistics bucket.
_FALLBACK_CATEGORY = "general_probability"

_KEYWORDS: dict[str, list[tuple[str, int]]] = {
    "normal_approximation": [
        ("central limit", 6), ("approximate", 5), ("approximately", 3),
        ("using the normal", 4), ("approximated", 4),
    ],
    "multivariate": [
        ("joint", 5), ("jointly", 5), ("marginal", 5), ("covariance", 6), ("correlation", 5),
        ("bivariate", 6), ("random variables x and y", 3), ("two continuous random variables", 3),
        ("f(x,y", 4), ("f (x,y", 4), ("p(x,y", 3),
    ],
    "insurance_payments": [
        ("deductible", 6), ("coinsurance", 6), ("policy limit", 6), ("reimburse", 5),
        ("benefit", 3), ("maximum covered", 5), ("per loss", 3), ("franchise", 5),
        ("covered loss", 4), ("policy pays", 4), ("claim payment", 3), ("up to a maximum", 4),
    ],
    "moments_transformations": [
        ("moment generating", 6), ("mgf", 5), ("variance", 3), ("standard deviation", 3),
        ("expected value", 3), ("percentile", 5), ("median", 3), ("coefficient of variation", 6),
        ("kth moment", 6), ("var(", 3), ("e(x", 2), ("e[x", 2), ("skewness", 5),
        ("transformation", 3), ("moments", 3),
    ],
    "univariate_distributions": [
        ("density function", 5), ("probability density", 5), ("cumulative distribution", 5),
        ("distribution function", 4), ("exponential", 5), ("poisson", 5), ("uniform", 4),
        ("binomial", 5), ("geometric", 5), ("gamma", 4), ("weibull", 5), ("pareto", 5),
        ("lognormal", 5), ("hypergeometric", 5), ("negative binomial", 6), ("survival function", 5),
        ("hazard", 5), ("pmf", 4), ("pdf", 4), ("probability mass", 5), ("probability function", 4),
    ],
    "general_probability": [
        ("conditional", 4), ("bayes", 5), ("mutually exclusive", 5), ("independent", 3),
        ("independence", 4), ("union", 4), ("intersection", 4), ("complement", 4),
        ("at least one", 2), ("disjoint", 4), ("venn", 5), ("exactly one", 2),
        ("neither", 2), ("urn", 3), ("probability tree", 4),
    ],
    "order_stats_other": [
        ("order statistic", 6), ("smallest", 4), ("largest", 4), ("kth smallest", 6),
        ("minimum of", 4), ("maximum of", 4), ("ith order", 6),
    ],
}


def _compile(keyword: str):
    """Word-boundary regex for plain-word cues; substring for symbolic ones.

    Word boundaries stop short words colliding inside others (e.g. "chi" in
    "which"); symbolic cues like ``f(x,y`` or ``var(`` can't use \\b.
    """
    if re.fullmatch(r"[a-z ]+", keyword):
        return ("re", re.compile(r"\b" + re.escape(keyword) + r"\b"))
    return ("sub", keyword)


_COMPILED = {
    key: [(_compile(kw), weight) for kw, weight in cues] for key, cues in _KEYWORDS.items()
}


def classify_heuristic(stem_text: str) -> str:
    """Return the best-matching category key, falling back to general probability."""
    text = stem_text.lower()
    best_key, best_score = _FALLBACK_CATEGORY, 0
    for key, cues in _COMPILED.items():
        score = 0
        for (kind, matcher), weight in cues:
            if (matcher.search(text) if kind == "re" else matcher in text):
                score += weight
        if score > best_score:
            best_key, best_score = key, score
    return best_key


# --- LLM classifier ---------------------------------------------------------
# Simple, high-volume classification — Haiku is the right cost/speed tradeoff.
_LLM_MODEL = "claude-haiku-4-5"
_BATCH_SIZE = 40
_EXCERPT_CHARS = 350

_LLM_SYSTEM = (
    "You classify SOA Exam P (Probability) sample questions into exactly one "
    "category each. The user gives a numbered list of question stems. Reply with "
    "ONLY a JSON object mapping each question number (as a string) to one category "
    "key — no prose, no code fences. Valid category keys:\n"
    + "\n".join(f"- {k}: {v}" for k, v in CATEGORIES.items())
)


def _batches(items: list, size: int):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def classify_llm(stems: dict[int, str], model: str = _LLM_MODEL) -> dict[int, str]:
    """Classify stems via the Anthropic API in batches; heuristic fallback.

    The static taxonomy system prompt is cached across batches (it is identical
    every call), so only the per-batch question list is freshly billed.
    """
    import json as _json

    from anthropic import Anthropic

    client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    valid = set(CATEGORIES)
    out: dict[int, str] = {}
    items = sorted(stems.items())

    for batch in _batches(items, _BATCH_SIZE):
        listing = "\n".join(
            f"{num}: {re.sub(r'\\s+', ' ', text)[:_EXCERPT_CHARS]}" for num, text in batch
        )
        try:
            msg = client.messages.create(
                model=model,
                max_tokens=2048,
                system=[{"type": "text", "text": _LLM_SYSTEM, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": listing}],
            )
            mapping = _json.loads(msg.content[0].text.strip())
        except Exception:
            mapping = {}
        for num, text in batch:
            key = mapping.get(str(num))
            out[num] = key if key in valid else classify_heuristic(text)
    return out


def write_review_csv(
    categories: dict[int, str], stems: dict[int, str], path: Path
) -> None:
    """Write ``number,category,stem_excerpt`` for manual review/correction."""
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["number", "category", "stem_excerpt"])
        for num in sorted(categories):
            excerpt = re.sub(r"\s+", " ", stems.get(num, ""))[:120]
            writer.writerow([num, categories[num], excerpt])


def categorize(
    stems: dict[int, str], use_llm: bool = False, review_path: Path | None = None
) -> dict[int, str]:
    """Classify all stems; optionally via LLM and/or writing a review CSV."""
    cats = classify_llm(stems) if use_llm else {n: classify_heuristic(t) for n, t in stems.items()}
    if review_path is not None:
        write_review_csv(cats, stems, review_path)
    return cats
