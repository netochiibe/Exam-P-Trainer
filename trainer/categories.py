"""The fixed Exam P category taxonomy.

Keys are stable identifiers stored in questions.json; labels are display-only.
Six core groups plus one catch-all.
"""

# Ordered so display follows the natural progression of the syllabus.
CATEGORIES: dict[str, str] = {
    "general_probability": "General Probability",
    "univariate_distributions": "Univariate Distributions",
    "moments_transformations": "Moments, MGFs & Transforms",
    "insurance_payments": "Insurance & Expected Payments",
    "multivariate": "Joint & Multivariate",
    "normal_approximation": "Normal Approximation (CLT)",
    "order_stats_other": "Order Statistics & Other",
}

# The catch-all bucket used when a question cannot be confidently classified.
DEFAULT_CATEGORY = "order_stats_other"


def label(key: str) -> str:
    """Display label for a category key, falling back to the key itself."""
    return CATEGORIES.get(key, key)


def keys() -> list[str]:
    """Category keys in display order."""
    return list(CATEGORIES.keys())