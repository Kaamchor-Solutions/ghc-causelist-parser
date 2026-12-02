"""Render the synthetic cause list text to a PDF, one text line per PDF line.

    python scripts/make_fixture_pdf.py [input.txt] [output.pdf]

Defaults to tests/fixtures/synthetic_daily_list.{txt,pdf}. Needs PyMuPDF.
Page breaks go after the " N/M" page markers, as in a printed list.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pymupdf as fitz

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "tests" / "fixtures" / "synthetic_daily_list.txt"
DST = ROOT / "tests" / "fixtures" / "synthetic_daily_list.pdf"

PAGE_W, PAGE_H = 595, 842  # A4 in points
MARGIN, LEADING, SIZE = 50, 13, 9


def render(text: str) -> bytes:
    pages: list[list[str]] = [[]]
    for line in text.splitlines():
        pages[-1].append(line)
        if re.fullmatch(r"\s*\d+/\d+\s*", line):
            pages.append([])
    if not pages[-1]:
        pages.pop()

    doc = fitz.open()
    for lines in pages:
        page = doc.new_page(width=PAGE_W, height=PAGE_H)
        y = MARGIN
        for line in lines:
            if y > PAGE_H - MARGIN:
                page = doc.new_page(width=PAGE_W, height=PAGE_H)
                y = MARGIN
            page.insert_text((MARGIN, y), line, fontname="cour", fontsize=SIZE)
            y += LEADING
    doc.set_metadata({"title": "Synthetic cause list (invented data)", "producer": "", "creator": ""})
    data = doc.tobytes(garbage=4, deflate=True, no_new_id=True)
    doc.close()
    return data


def main(argv: list[str]) -> int:
    src = Path(argv[1]) if len(argv) > 1 else SRC
    dst = Path(argv[2]) if len(argv) > 2 else DST
    dst.write_bytes(render(src.read_text(encoding="utf-8")))
    print(f"wrote {dst} ({dst.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
