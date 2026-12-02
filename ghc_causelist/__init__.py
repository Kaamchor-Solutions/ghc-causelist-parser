"""Parse Gauhati High Court cause lists into court sections and find cases in them."""

from .extract import extract_text
from .match import CaseMatch, normalize_case_no, scan_causelist_for_cases
from .models import PDF_TYPES, CauseListDocument, CourtSection
from .parser import CASE_NUM_RE, CATEGORY_HEADERS, parse_causelist

__all__ = [
    "CASE_NUM_RE",
    "CATEGORY_HEADERS",
    "PDF_TYPES",
    "CaseMatch",
    "CauseListDocument",
    "CourtSection",
    "extract_text",
    "normalize_case_no",
    "parse_causelist",
    "scan_causelist_for_cases",
]

__version__ = "0.1.0"
