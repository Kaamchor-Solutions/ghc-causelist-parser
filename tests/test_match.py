"""Tests for ghc_causelist.match: case number normalization and matching."""
from __future__ import annotations

from datetime import date

from ghc_causelist.match import normalize_case_no, scan_causelist_for_cases
from ghc_causelist.models import CauseListDocument, CourtSection


class TestNormalizeCaseNo:
    def test_strips_spaces_around_slashes(self):
        assert normalize_case_no("WP(C) / 483 / 2017") == "WP(C)/483/2017"

    def test_uppercases(self):
        assert normalize_case_no("wp(c)/483/2017") == "WP(C)/483/2017"

    def test_collapses_internal_spaces(self):
        assert normalize_case_no("Crl.A. / 429 / 2025") == "CRL.A./429/2025"

    def test_strips_leading_trailing_whitespace(self):
        assert normalize_case_no("  WP(C)/1/2025  ") == "WP(C)/1/2025"

    def test_already_normalized(self):
        assert normalize_case_no("WP(C)/483/2017") == "WP(C)/483/2017"


def _make_court(
    court_no: int = 1,
    judges: list[str] | None = None,
    bench_type: str = "Single Bench",
    raw_text: str = "",
    categories: dict | None = None,
) -> CourtSection:
    return CourtSection(
        court_no=court_no,
        judges=judges or ["JUSTICE MR SHARMA"],
        bench_type=bench_type,
        categories=categories or {"MOTION": raw_text},
        raw_text=raw_text,
        case_count=0,
    )


def _make_doc(courts: list[CourtSection]) -> CauseListDocument:
    return CauseListDocument(
        list_date=date(2026, 3, 5),
        list_type="Daily List",
        list_type_code="dl",
        courts=courts,
        raw_text="",
        page_count=1,
        pdf_url="",
    )


class TestScanCauselistForCases:
    def test_finds_matching_case(self):
        court = _make_court(
            court_no=3,
            raw_text="1. WP(C)/483/2017  Petitioner v Respondent",
        )
        doc = _make_doc([court])
        targets = {"WP(C)/483/2017"}
        result = scan_causelist_for_cases(doc, targets)
        assert "WP(C)/483/2017" in result
        match = result["WP(C)/483/2017"][0]
        assert match.court_no == 3

    def test_no_match_when_case_not_in_doc(self):
        court = _make_court(raw_text="1. WP(C)/999/2020 Foo v Bar")
        doc = _make_doc([court])
        result = scan_causelist_for_cases(doc, {"WP(C)/483/2017"})
        assert result == {}

    def test_normalizes_before_matching(self):
        court = _make_court(raw_text="1. WP(C) / 483 / 2017 Foo v Bar")
        doc = _make_doc([court])
        result = scan_causelist_for_cases(doc, {"WP(C)/483/2017"})
        assert "WP(C)/483/2017" in result

    def test_finds_original_side_suit(self):
        # Regression: CS(OS) original-side civil suits were invisible to the
        # scanner before CASE_NUM_RE learned the optional "(OS)" qualifier.
        court = _make_court(
            court_no=5,
            raw_text="3. CS(OS)/1/2025  ABC Pvt Ltd v. State of Assam",
        )
        doc = _make_doc([court])
        result = scan_causelist_for_cases(doc, {"CS(OS)/1/2025"})
        assert "CS(OS)/1/2025" in result
        assert result["CS(OS)/1/2025"][0].court_no == 5

    def test_deduplicates_same_case_same_court(self):
        # Case appears in both raw_text and a category — should only appear once per (case, court)
        court = _make_court(
            raw_text="WP(C)/483/2017 appears twice WP(C)/483/2017",
            categories={"MOTION": "WP(C)/483/2017 appears twice WP(C)/483/2017"},
        )
        doc = _make_doc([court])
        result = scan_causelist_for_cases(doc, {"WP(C)/483/2017"})
        assert len(result["WP(C)/483/2017"]) == 1

    def test_multiple_courts_same_case(self):
        court1 = _make_court(court_no=1, raw_text="WP(C)/1/2025 Foo v Bar")
        court2 = _make_court(court_no=2, raw_text="WP(C)/1/2025 Foo v Bar")
        doc = _make_doc([court1, court2])
        result = scan_causelist_for_cases(doc, {"WP(C)/1/2025"})
        assert len(result["WP(C)/1/2025"]) == 2

    def test_empty_targets(self):
        court = _make_court(raw_text="WP(C)/1/2025 Foo")
        doc = _make_doc([court])
        result = scan_causelist_for_cases(doc, set())
        assert result == {}

    def test_empty_doc(self):
        doc = _make_doc([])
        result = scan_causelist_for_cases(doc, {"WP(C)/1/2025"})
        assert result == {}

    def test_extracts_item_no_standalone_line(self):
        # Common PDF layout: serial number alone on the line above the case no.
        court = _make_court(
            raw_text="MOTION\n2\nWP(C)/483/2017\nFatima v. State",
            categories={"MOTION": "2\nWP(C)/483/2017\nFatima v. State"},
        )
        doc = _make_doc([court])
        result = scan_causelist_for_cases(doc, {"WP(C)/483/2017"})
        assert result["WP(C)/483/2017"][0].item_no == 2

    def test_extracts_item_no_inline_prefix(self):
        # Condensed layout: "N." prefixes the case number on the same line.
        court = _make_court(raw_text="1. WP(C)/483/2017  Petitioner v Respondent")
        doc = _make_doc([court])
        result = scan_causelist_for_cases(doc, {"WP(C)/483/2017"})
        assert result["WP(C)/483/2017"][0].item_no == 1

    def test_item_no_none_when_no_serial(self):
        # IA continuation under "WITH" — no serial of its own.
        court = _make_court(raw_text="WITH\nWP(C)/483/2017 Foo v Bar")
        doc = _make_doc([court])
        result = scan_causelist_for_cases(doc, {"WP(C)/483/2017"})
        assert result["WP(C)/483/2017"][0].item_no is None
