"""Data models for Gauhati High Court cause list documents."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass
class CourtSection:
    """A single court's section within a cause list PDF."""

    court_no: int
    judges: list[str]
    bench_type: str  # "DIVISION BENCH", "SINGLE BENCH", etc.
    categories: dict[str, str]  # category_name -> raw text
    raw_text: str  # full text of this court section
    case_count: int = 0  # approximate count of cases

    @property
    def judges_short(self) -> list[str]:
        """Judge names without 'HONOURABLE' prefix."""
        cleaned = []
        for j in self.judges:
            name = j
            for prefix in ("HONOURABLE ", "HON'BLE ", "HON. "):
                name = name.replace(prefix, "")
            cleaned.append(name.strip())
        return cleaned

    @property
    def judges_display(self) -> str:
        """Formatted judge names for display."""
        return "\n".join(f"  👨‍⚖️ {j}" for j in self.judges_short)


@dataclass
class CauseListDocument:
    """A complete cause list document parsed from a PDF."""

    list_date: date
    list_type: str  # "Daily", "Supplementary", "Lawazima", "Notices", "Holiday"
    list_type_code: str  # "dl", "sl", "lz", "no", "hl"
    courts: list[CourtSection]
    raw_text: str
    page_count: int = 0
    pdf_url: str = ""
    pdf_bytes: bytes = field(default=b"", repr=False)

    @property
    def total_cases(self) -> int:
        return sum(c.case_count for c in self.courts)

    def get_court(self, court_no: int) -> CourtSection | None:
        """Get a specific court section by number."""
        for c in self.courts:
            if c.court_no == court_no:
                return c
        return None

    def search(self, query: str, max_results: int = 20) -> list[tuple[CourtSection, str]]:
        """Search across all courts. Returns (court, matching_context) tuples."""
        query_lower = query.lower()
        results: list[tuple[CourtSection, str]] = []

        for court in self.courts:
            text_lower = court.raw_text.lower()
            if query_lower not in text_lower:
                continue

            # Extract context around matches
            lines = court.raw_text.split("\n")
            matching_blocks: list[str] = []
            i = 0
            while i < len(lines):
                if query_lower in lines[i].lower():
                    # Grab surrounding context (5 lines before, 5 after)
                    start = max(0, i - 5)
                    end = min(len(lines), i + 6)
                    block = "\n".join(lines[start:end]).strip()
                    if block and block not in matching_blocks:
                        matching_blocks.append(block)
                    i = end  # skip ahead to avoid overlapping blocks
                else:
                    i += 1

            for block in matching_blocks:
                results.append((court, block))
                if len(results) >= max_results:
                    return results

        return results


# Cause list types published by the Gauhati High Court, by code
PDF_TYPES: dict[str, str] = {
    "dl": "Daily List",
    "sl": "Supplementary List",
    "lz": "Lawazima",
    "no": "Notices",
    "hl": "Holiday List",
}
