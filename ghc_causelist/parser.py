"""Parse cause list text into structured court sections."""

from __future__ import annotations

import logging
import re
from datetime import date

from .models import PDF_TYPES, CauseListDocument, CourtSection

logger = logging.getLogger(__name__)

# Known case category headers in GHC cause lists
CATEGORY_HEADERS = {
    "MOTION", "ADMISSION", "ORDERS", "HEARING",
    "FOR ORDERS", "FOR HEARING", "AFTER LUNCH",
    "AFTER LUNCH ORDERS", "AFTER LUNCH HEARING",
    "AFTER LUNCH MOTION", "AFTER LUNCH ADMISSION",
    "SUPPLEMENTARY", "FOR JUDGMENT", "LAWAZIMA",
    "PRODUCTION", "CONTEMPT", "FOR DIRECTIONS",
}

# Pattern matching case numbers (e.g., WP(C)/483/2017, W.P.(Crl.)/81/2025,
# Crl.A./429/2025, Cont.Cas(C)/641/2024). The parenthetical court-type markers
# carry an optional trailing dot — "(Crl.)" and "(C)" both occur in GHC lists —
# so \.? sits before each closing paren.
CASE_NUM_RE = re.compile(
    r"(?:W\.?P\.?\(?(?:C(?:rl)?|Crl)?\.?\)?|WA|Crl\.?(?:A|Pet|Rev|MC)?\.?|"
    r"CRP|MAC|RSA|RFA|MFA|FA|SA|PIL|Cont\.?(?:Cas)?(?:\(C(?:rl)?\.?\))?|RP|Rev|MC|"
    r"BA|AB|I\.A\.?\(?Civil\)?|Death Sentence Ref\.|"
    r"SLP|ARBIT|Test|Mat\.?App|CO|CS|EX|OP|"
    r"Civil Rule|Criminal Rule|Election Petition)"
    # Optional original-side / commercial qualifier on the type code, e.g.
    # CS(OS), CS(COMM). Types that bake in their own parens (WP(C),
    # Cont.Cas(C)) match those alternatives above and leave this group empty.
    # The strict /<number>/<year> tail anchors this so it can't over-match
    # stray parentheticals. Without it, original-side suits like CS(OS)/1/2025
    # would be invisible to the case scanner.
    r"(?:\([A-Za-z][A-Za-z.&]{0,7}\))?"
    r"\s*/\s*\d+\s*/\s*\d{4}",
    re.IGNORECASE,
)


def parse_causelist(
    raw_text: str,
    list_date: date,
    list_type_code: str,
    pdf_url: str = "",
    page_count: int = 0,
    pdf_bytes: bytes = b"",
) -> CauseListDocument:
    """Parse extracted PDF text into a structured CauseListDocument."""

    courts = _split_into_courts(raw_text)

    return CauseListDocument(
        list_date=list_date,
        list_type=PDF_TYPES.get(list_type_code, list_type_code),
        list_type_code=list_type_code,
        courts=courts,
        raw_text=raw_text,
        page_count=page_count,
        pdf_url=pdf_url,
        pdf_bytes=pdf_bytes,
    )


def _split_into_courts(text: str) -> list[CourtSection]:
    """Split full text into individual court sections."""

    # Split on "BEFORE:" which marks each new court
    # The text before the first "BEFORE:" is the document header
    parts = re.split(r"\nBEFORE:\s*\n", text)

    if len(parts) <= 1:
        # No court sections found; try alternate pattern
        parts = re.split(r"BEFORE:\s*\n", text)

    courts: list[CourtSection] = []
    skipped = 0

    for part in parts[1:]:  # Skip the header
        court = _parse_court_section(part)
        if court:
            courts.append(court)
        else:
            skipped += 1
            logger.debug("Skipped court section (no COURT NO found): %.80s", part.strip())

    # Merge sections with the same court number
    merged: dict[int, CourtSection] = {}
    for court in courts:
        if court.court_no in merged:
            existing = merged[court.court_no]
            # Merge: combine judges, categories, raw text
            all_judges = existing.judges + [
                j for j in court.judges if j not in existing.judges
            ]
            combined_cats = dict(existing.categories)
            for cat, cat_text in court.categories.items():
                if cat in combined_cats:
                    combined_cats[cat] += "\n" + cat_text
                else:
                    combined_cats[cat] = cat_text
            combined_text = existing.raw_text + "\n\n" + court.raw_text

            merged[court.court_no] = CourtSection(
                court_no=court.court_no,
                judges=all_judges,
                bench_type=existing.bench_type,
                categories=combined_cats,
                raw_text=combined_text,
                case_count=existing.case_count + court.case_count,
            )
        else:
            merged[court.court_no] = court

    result = sorted(merged.values(), key=lambda c: c.court_no)
    if skipped:
        logger.info("Parsed %d court sections (%d skipped)", len(result), skipped)
    else:
        logger.info("Parsed %d court sections", len(result))
    return result


def _parse_court_section(text: str) -> CourtSection | None:
    """Parse a single court section from text."""

    lines = text.split("\n")

    # Extract judges (lines containing JUSTICE before COURT NO)
    judges: list[str] = []
    court_no = 0
    bench_type = ""
    content_start = 0

    for i, line in enumerate(lines):
        stripped = line.strip()

        if "JUSTICE" in stripped.upper():
            judges.append(stripped)

        court_match = re.search(r"COURT\s*NO[:\s]+(\d+)", stripped, re.IGNORECASE)
        if court_match:
            court_no = int(court_match.group(1))
            # Look for bench type on same or next line
            if "DIVISION" in stripped.upper():
                bench_type = "Division Bench"
            elif "SINGLE" in stripped.upper():
                bench_type = "Single Bench"
            elif i + 1 < len(lines):
                next_line = lines[i + 1].strip().upper()
                if "DIVISION" in next_line:
                    bench_type = "Division Bench"
                elif "SINGLE" in next_line:
                    bench_type = "Single Bench"

            # Content starts after the dashed separator line
            for j in range(i + 1, min(i + 5, len(lines))):
                if re.match(r"^-{20,}", lines[j].strip()):
                    content_start = j + 1
                    break
            else:
                content_start = i + 2
            break

    if court_no == 0:
        return None

    # Skip header lines (Sr.No., Case Number, etc.)
    while content_start < len(lines):
        line = lines[content_start].strip()
        if line in ("", "Sr.No. Case Number") or line.startswith("Main Parties") or \
           line.startswith("Petitioner") or line.startswith("Respondent") or \
           re.match(r"^-{10,}", line):
            content_start += 1
        else:
            break

    # The rest is the actual cause list content
    # Trim trailing leave notes and page markers
    content_lines = lines[content_start:]

    # Remove trailing leave notes
    trimmed: list[str] = []
    for line in content_lines:
        if re.match(r"LEAVE\s+NOTE", line.strip(), re.IGNORECASE):
            break
        # Remove page number markers like " 3/3"
        if re.match(r"^\s*\d+/\d+\s*$", line.strip()):
            continue
        trimmed.append(line)

    raw_content = "\n".join(trimmed).strip()

    # Parse categories within this court section
    categories = _extract_categories(raw_content)

    # Count approximate number of cases
    case_count = len(CASE_NUM_RE.findall(raw_content))

    if not bench_type:
        bench_type = "Division Bench" if len(judges) > 1 else "Single Bench"

    return CourtSection(
        court_no=court_no,
        judges=judges,
        bench_type=bench_type,
        categories=categories,
        raw_text=raw_content,
        case_count=case_count,
    )


def _extract_categories(text: str) -> dict[str, str]:
    """Extract case categories and their content from court text."""
    categories: dict[str, str] = {}
    current_cat = "GENERAL"
    current_lines: list[str] = []

    for line in text.split("\n"):
        stripped = line.strip().upper()
        # Check if this line is a category header
        if stripped in CATEGORY_HEADERS:
            if current_lines:
                categories[current_cat] = "\n".join(current_lines).strip()
            current_cat = stripped
            current_lines = []
        else:
            current_lines.append(line)

    if current_lines:
        categories[current_cat] = "\n".join(current_lines).strip()

    return categories
