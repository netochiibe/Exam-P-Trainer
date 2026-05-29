"""Locate stem / options / solution regions and crop them to PNG.

Region boundaries come from word positions (pdfplumber); the actual rasterising
and cropping is done with PyMuPDF. Math is never parsed as text — only the
question number, the option letters, and rough stem text (for categorisation)
are read.

Page geometry (US Letter, 612x792 pt) determined from the SOA PDFs:
- Question / solution numbers sit at the left margin, x0 ~= 72.
- Option letters ``(A)``-``(E)`` are indented at x0 ~= 108.
- Body content runs from top ~= 75 down to a "Page X of Y" footer at top ~= 747.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import fitz  # PyMuPDF
import pdfplumber
from PIL import Image

# --- Geometry constants (points) -------------------------------------------
LEFT_MARGIN_MAX = 85      # x0 tolerance for a left-margin number token
OPTION_X_MAX = 130        # x0 tolerance for an "(A)" option token
CONTENT_TOP = 68.0        # top of body content (above first text line)
CONTENT_BOTTOM = 742.0    # just above the page-number footer (top ~= 747)
X_LEFT = 54.0             # crop left edge (trims page margin, keeps content)
X_RIGHT = 586.0           # crop right edge
DPI = 150                 # rasterisation resolution

# Question/solution numbers end in a period — but at least one stem (#286) has a
# stray comma typo, so tolerate either terminator for a lone left-margin number.
QNUM_RE = re.compile(r"^(\d+)[.,]$")
# Most options are "(A)"; a few questions use the variant "A)" (no leading paren).
OPTION_A_RE = re.compile(r"^\(?A\)$")

# The SOA PDFs have a malformed structure tree; PyMuPDF logs a harmless warning
# per page during rasterisation. Suppress it to keep build output readable.
fitz.TOOLS.mupdf_display_errors(False)


@dataclass
class Marker:
    """A detected boundary: a numbered item at a position in the document."""
    number: int
    page: int
    top: float


@dataclass
class Region:
    """A vertical slice of the document, possibly spanning pages."""
    start_page: int
    start_top: float
    end_page: int
    end_top: float


# --- Marker detection -------------------------------------------------------
def _question_markers(pdf: pdfplumber.PDF) -> list[Marker]:
    """Left-margin ``N.`` tokens, filtered to a strictly increasing sequence."""
    raw: list[Marker] = []
    for pi, page in enumerate(pdf.pages):
        for w in page.extract_words():
            if w["x0"] <= LEFT_MARGIN_MAX:
                m = QNUM_RE.match(w["text"])
                if m:
                    raw.append(Marker(int(m.group(1)), pi, w["top"]))
    # Drop out-of-order false positives (stray "2." inside a stem, etc.).
    markers: list[Marker] = []
    last = 0
    for mk in raw:
        if mk.number > last:
            markers.append(mk)
            last = mk.number
    return markers


def _solution_markers(pdf: pdfplumber.PDF) -> list[Marker]:
    """Left-margin ``N.`` tokens immediately followed by ``Solution:``."""
    raw: list[Marker] = []
    for pi, page in enumerate(pdf.pages):
        words = page.extract_words()
        for i, w in enumerate(words):
            if w["x0"] > LEFT_MARGIN_MAX:
                continue
            m = QNUM_RE.match(w["text"])
            if not m:
                continue
            # Confirm the next token on roughly the same line is "Solution:".
            nxt = words[i + 1] if i + 1 < len(words) else None
            if nxt and nxt["text"].startswith("Solution") and abs(nxt["top"] - w["top"]) < 5:
                raw.append(Marker(int(m.group(1)), pi, w["top"]))
    markers: list[Marker] = []
    last = 0
    for mk in raw:
        if mk.number > last:
            markers.append(mk)
            last = mk.number
    return markers


def _first_option_top(page: pdfplumber.page.Page, after_top: float) -> float | None:
    """Top of the first ``(A)`` on a page at/below ``after_top``, if any."""
    candidates = [
        w["top"]
        for w in page.extract_words()
        if w["x0"] <= OPTION_X_MAX and OPTION_A_RE.match(w["text"]) and w["top"] >= after_top - 1
    ]
    return min(candidates) if candidates else None


def _find_options_start(pdf: pdfplumber.PDF, q: Marker, q_next: Marker | None) -> tuple[int, float] | None:
    """Locate the ``(A)`` that opens question ``q``'s option block.

    Searches from ``q``'s page/line up to the start of the next question.
    """
    last_page = q_next.page if q_next else len(pdf.pages) - 1
    for pi in range(q.page, last_page + 1):
        after = q.top if pi == q.page else CONTENT_TOP
        before = q_next.top if (q_next and pi == q_next.page) else CONTENT_BOTTOM
        top = _first_option_top(pdf.pages[pi], after)
        if top is not None and top < before:
            return pi, top
    return None


# --- Rasterising & cropping -------------------------------------------------
class PageRasterizer:
    """Lazily rasterise PDF pages to PIL images, evicting old pages.

    Markers are processed in increasing page order, so once we move past a page
    it is never needed again and can be dropped to bound memory.
    """

    def __init__(self, pdf_path: str | Path, dpi: int = DPI):
        self._doc = fitz.open(str(pdf_path))
        self._scale = dpi / 72.0
        self._cache: dict[int, Image.Image] = {}

    @property
    def scale(self) -> float:
        return self._scale

    def get(self, page_index: int) -> Image.Image:
        if page_index not in self._cache:
            pix = self._doc[page_index].get_pixmap(matrix=fitz.Matrix(self._scale, self._scale))
            self._cache[page_index] = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        return self._cache[page_index]

    def evict_before(self, page_index: int) -> None:
        for p in [p for p in self._cache if p < page_index]:
            del self._cache[p]

    def close(self) -> None:
        self._doc.close()


def _crop_region(raster: PageRasterizer, region: Region) -> Image.Image:
    """Crop a (possibly multi-page) region and stitch slices vertically."""
    s = raster.scale
    x0, x1 = int(X_LEFT * s), int(X_RIGHT * s)
    parts: list[Image.Image] = []
    for p in range(region.start_page, region.end_page + 1):
        img = raster.get(p)
        y_top = region.start_top if p == region.start_page else CONTENT_TOP
        y_bot = region.end_top if p == region.end_page else CONTENT_BOTTOM
        box = (x0, int(y_top * s), min(x1, img.width), min(int(y_bot * s), img.height))
        if box[3] > box[1]:
            parts.append(img.crop(box))
    if not parts:
        return Image.new("RGB", (1, 1), "white")
    if len(parts) == 1:
        return parts[0]
    width = max(p.width for p in parts)
    stitched = Image.new("RGB", (width, sum(p.height for p in parts)), "white")
    y = 0
    for p in parts:
        stitched.paste(p, (0, y))
        y += p.height
    return stitched


def _save(img: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)


# --- Public entry points ----------------------------------------------------
@dataclass
class QuestionExtract:
    number: int
    stem_img: str | None
    options_img: str | None
    stem_text: str


def extract_questions(
    quest_pdf: str | Path, stems_dir: Path, options_dir: Path, dpi: int = DPI
) -> tuple[list[QuestionExtract], list[int]]:
    """Crop stem + options images for every question; return metadata + failures."""
    results: list[QuestionExtract] = []
    failures: list[int] = []
    with pdfplumber.open(str(quest_pdf)) as pdf:
        markers = _question_markers(pdf)
        raster = PageRasterizer(quest_pdf, dpi)
        try:
            for idx, q in enumerate(markers):
                raster.evict_before(q.page)
                q_next = markers[idx + 1] if idx + 1 < len(markers) else None
                opt = _find_options_start(pdf, q, q_next)

                # Rough stem text for categorisation (words between start & options).
                stem_text = _stem_text(pdf, q, opt, q_next)

                stem_path = stems_dir / f"{q.number:03d}.png"
                opt_path = options_dir / f"{q.number:03d}.png"
                stem_img = opt_img = None
                try:
                    if opt is not None:
                        opt_page, opt_top = opt
                        _save(_crop_region(raster, Region(q.page, q.top, opt_page, opt_top)), stem_path)
                        end_p, end_t = _region_end(q_next, opt_page)
                        _save(_crop_region(raster, Region(opt_page, opt_top, end_p, end_t)), opt_path)
                        stem_img, opt_img = str(stem_path), str(opt_path)
                    else:
                        # No options found — crop the whole block as the stem.
                        end_p, end_t = _region_end(q_next, q.page)
                        _save(_crop_region(raster, Region(q.page, q.top, end_p, end_t)), stem_path)
                        stem_img = str(stem_path)
                        failures.append(q.number)
                except Exception:
                    failures.append(q.number)
                results.append(QuestionExtract(q.number, stem_img, opt_img, stem_text))
        finally:
            raster.close()
    return results, failures


def extract_solutions(
    sol_pdf: str | Path, solutions_dir: Path, dpi: int = DPI
) -> dict[int, str]:
    """Crop one solution image per question; return ``{number: image_path}``."""
    images: dict[int, str] = {}
    with pdfplumber.open(str(sol_pdf)) as pdf:
        markers = _solution_markers(pdf)
        n_pages = len(pdf.pages)
        raster = PageRasterizer(sol_pdf, dpi)
        try:
            for idx, s in enumerate(markers):
                raster.evict_before(s.page)
                s_next = markers[idx + 1] if idx + 1 < len(markers) else None
                end_p, end_t = _region_end(s_next, n_pages - 1)
                path = solutions_dir / f"{s.number:03d}.png"
                try:
                    _save(_crop_region(raster, Region(s.page, s.top, end_p, end_t)), path)
                    images[s.number] = str(path)
                except Exception:
                    pass
        finally:
            raster.close()
    return images


def _region_end(next_marker: Marker | None, fallback_page: int) -> tuple[int, float]:
    """End boundary: top of the next item, or the bottom of the fallback page."""
    if next_marker is not None:
        return next_marker.page, next_marker.top
    return fallback_page, CONTENT_BOTTOM


def _stem_text(
    pdf: pdfplumber.PDF, q: Marker, opt: tuple[int, float] | None, q_next: Marker | None
) -> str:
    """Concatenate words from the stem region — rough text for categorisation."""
    end_page, end_top = (opt[0], opt[1]) if opt else _region_end(q_next, q.page)
    words: list[str] = []
    for pi in range(q.page, end_page + 1):
        lo = q.top if pi == q.page else CONTENT_TOP
        hi = end_top if pi == end_page else CONTENT_BOTTOM
        for w in pdf.pages[pi].extract_words():
            if lo - 1 <= w["top"] < hi:
                words.append(w["text"])
    return " ".join(words)
