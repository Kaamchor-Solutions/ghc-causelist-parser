"""Find given case numbers in a parsed cause list."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from .models import CauseListDocument
from .parser import CASE_NUM_RE

logger = logging.getLogger(__name__)


@dataclass
class CaseMatch:
    case_no: str       # normalized
    court_no: int
    judges: list[str]
    bench_type: str
    category: str
    case_name: str = ""  # "Petitioner v. Respondent"; left for the caller to fill
    item_no: int | None = None  # serial/item number within the court's list (None if not found)


def normalize_case_no(case_no: str) -> str:
    """Normalize case number: strip whitespace around slashes, collapse spaces, uppercase."""
    normalized = re.sub(r"\s*/\s*", "/", case_no.strip())
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized.upper()


# Serial/item number introducing a case entry. GHC PDFs use two layouts:
#   • standalone — the number sits alone on the line above the case number
#       ("MOTION\n2\nWP(C)/483/2017")  ← pymupdf emits each cell as its own line
#   • inline — the number prefixes the case number on the same line
#       ("2. WP(C)/483/2017")          ← seen in some extracted/condensed text
_INLINE_ITEM_RE = re.compile(r"(\d{1,4})\.?\s*$")   # leading "2. " / "2 " on the case-no line
_STANDALONE_ITEM_RE = re.compile(r"^(\d{1,4})\.?$")  # a line that is only "2" or "2."


def _extract_item_no(text: str, match_start: int) -> int | None:
    """Find the cause-list serial (item) number introducing the case at ``match_start``.

    Handles both PDF layouts. Returns None when no plausible serial is adjacent
    (e.g. IA continuations listed under a "WITH" header share the parent's item
    number and carry none of their own).
    """
    prefix = text[:match_start]
    nl = prefix.rfind("\n")
    same_line = prefix[nl + 1:]

    # Inline: "2. WP(C)/483/2017" — accept only when the number is the sole token
    # before the case number (guards against trailing digits in surrounding text).
    m = _INLINE_ITEM_RE.search(same_line)
    if m and same_line[:m.start()].strip() == "":
        return int(m.group(1))

    # Standalone: the case number is alone on its line; the serial is the nearest
    # non-empty line above it. If that line isn't a bare number, there's no serial.
    if same_line.strip() == "":
        for line in reversed(prefix[:nl].split("\n")):
            if not line.strip():
                continue
            sm = _STANDALONE_ITEM_RE.match(line.strip())
            return int(sm.group(1)) if sm else None
    return None


def scan_causelist_for_cases(
    doc: CauseListDocument,
    target_case_nos: set[str],
) -> dict[str, list[CaseMatch]]:
    """Scan a cause list document for target case numbers.

    Returns dict: normalized_case_no -> list[CaseMatch] (deduplicated by court_no).
    """
    results: dict[str, list[CaseMatch]] = {}
    seen: set[tuple[str, int]] = set()  # (normalized_case_no, court_no)

    for court in doc.courts:
        # Collect all text to search: category values + raw_text
        texts_with_category: list[tuple[str, str]] = []
        for cat_name, cat_text in court.categories.items():
            texts_with_category.append((cat_text, cat_name))
        # Also search raw_text to catch cases not yet categorized
        texts_with_category.append((court.raw_text, "GENERAL"))

        for text, category in texts_with_category:
            for match in CASE_NUM_RE.finditer(text):
                raw = match.group(0)
                normalized = normalize_case_no(raw)
                if normalized not in target_case_nos:
                    continue
                key = (normalized, court.court_no)
                if key in seen:
                    continue
                seen.add(key)

                cm = CaseMatch(
                    case_no=normalized,
                    court_no=court.court_no,
                    judges=court.judges_short,
                    bench_type=court.bench_type,
                    category=category,
                    item_no=_extract_item_no(text, match.start()),
                )
                results.setdefault(normalized, []).append(cm)

    return results
