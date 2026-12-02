"""Extract text from a cause list PDF you already have.

Needs PyMuPDF: ``pip install 'ghc-causelist-parser[pdf]'``. Text parsing does not.
"""

from __future__ import annotations


def extract_text(pdf_bytes: bytes) -> tuple[str, int]:
    """Extract text from PDF bytes using pymupdf.

    Returns (full_text, page_count).
    """
    try:
        import pymupdf as fitz
    except ImportError as exc:
        raise ImportError(
            "Reading PDFs needs PyMuPDF. Install it with: "
            "pip install 'ghc-causelist-parser[pdf]'"
        ) from exc

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        pages = [page.get_text() for page in doc]
    finally:
        doc.close()

    full_text = "\n".join(pages)
    return full_text, len(pages)
