"""End-to-end tests on the synthetic cause list, as text and as PDF."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from ghc_causelist import (
    extract_text,
    normalize_case_no,
    parse_causelist,
    scan_causelist_for_cases,
)
from ghc_causelist.cli import main

FIXTURES = Path(__file__).parent / "fixtures"
TXT = FIXTURES / "synthetic_daily_list.txt"
PDF = FIXTURES / "synthetic_daily_list.pdf"
LIST_DATE = date(2026, 1, 12)


def _check_document(doc):
    assert doc.list_type == "Daily List"
    assert [c.court_no for c in doc.courts] == [1, 4, 7]

    court1 = doc.get_court(1)
    assert court1.bench_type == "Division Bench"
    assert court1.judges_short == [
        "THE CHIEF JUSTICE ARUNA VERMA",
        "MR. JUSTICE KAMAL HAZARIKA",
    ]
    assert set(court1.categories) == {"MOTION", "HEARING"}
    # WP(C), WA, the I.A. listed WITH it, and the PIL. The leave note is trimmed.
    assert court1.case_count == 4
    assert "LEAVE" not in court1.raw_text

    # Court 4 appears twice in the list and is merged into one section.
    court4 = doc.get_court(4)
    assert court4.bench_type == "Single Bench"
    assert court4.judges_short == ["MRS. JUSTICE MEERA BORA"]
    assert court4.case_count == 4
    assert "CS(OS)/1/2025" in court4.categories["FOR ORDERS"]
    assert "2001" in court4.categories["FOR ORDERS"]

    court7 = doc.get_court(7)
    assert set(court7.categories) == {"MOTION", "AFTER LUNCH"}
    assert court7.case_count == 3

    assert doc.total_cases == 11

    found = scan_causelist_for_cases(
        doc,
        {
            normalize_case_no(c)
            for c in ("WP(C)/1234/2025", "wp(c) / 2001 / 2025", "MAC/123/2024",
                      "I.A.(Civil)/77/2025", "WP(C)/9999/2025")
        },
    )
    assert set(found) == {"WP(C)/1234/2025", "WP(C)/2001/2025", "MAC/123/2024",
                          "I.A.(CIVIL)/77/2025"}
    assert found["WP(C)/1234/2025"][0].court_no == 1
    assert found["WP(C)/1234/2025"][0].category == "MOTION"
    assert found["WP(C)/1234/2025"][0].item_no == 1
    assert found["WP(C)/2001/2025"][0].court_no == 4
    assert found["WP(C)/2001/2025"][0].item_no == 4
    assert found["MAC/123/2024"][0].item_no == 1          # inline "1. MAC/..." layout
    assert found["I.A.(CIVIL)/77/2025"][0].item_no is None  # listed WITH, no serial


def test_text_fixture():
    doc = parse_causelist(TXT.read_text(encoding="utf-8"), LIST_DATE, "dl")
    _check_document(doc)


def test_pdf_fixture():
    pytest.importorskip("pymupdf")
    text, pages = extract_text(PDF.read_bytes())
    assert pages == 3
    doc = parse_causelist(text, LIST_DATE, "dl", page_count=pages)
    assert doc.page_count == 3
    _check_document(doc)


def test_pdf_fixture_is_current():
    """The committed PDF is what scripts/make_fixture_pdf.py renders from the text."""
    pytest.importorskip("pymupdf")
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "make_fixture_pdf", Path(__file__).parents[1] / "scripts" / "make_fixture_pdf.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rendered = mod.render(TXT.read_text(encoding="utf-8"))
    assert extract_text(rendered)[0] == extract_text(PDF.read_bytes())[0]


@pytest.mark.parametrize("path", [TXT, PDF], ids=["txt", "pdf"])
def test_cli_json(path, capsys):
    if path.suffix == ".pdf":
        pytest.importorskip("pymupdf")
    rc = main(["parse", str(path), "--date", "2026-01-12", "--type", "dl", "--json",
               "--case", "WP(C)/1234/2025", "--case", "RSA/1/1999"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["list_date"] == "2026-01-12"
    assert out["list_type"] == "Daily List"
    assert out["total_cases"] == 11
    assert [c["court_no"] for c in out["courts"]] == [1, 4, 7]
    assert out["matches"]["WP(C)/1234/2025"][0]["court_no"] == 1
    assert out["not_found"] == ["RSA/1/1999"]


def test_cli_text_output(capsys):
    assert main(["parse", str(TXT), "--date", "2026-01-12"]) == 0
    out = capsys.readouterr().out
    assert "Daily List for 2026-01-12: 3 courts, 11 case numbers" in out


def test_cli_pdf_without_pymupdf(monkeypatch, capsys):
    """Without the [pdf] extra, a PDF gives a clear install hint, not a traceback."""
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name in ("pymupdf", "fitz"):
            raise ImportError("no pymupdf")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    assert main(["parse", str(PDF)]) == 2
    assert "ghc-causelist-parser[pdf]" in capsys.readouterr().err
