"""Tests for ghc_causelist.parser."""

from datetime import date

from ghc_causelist.parser import (
    CASE_NUM_RE,
    _extract_categories,
    _parse_court_section,
    _split_into_courts,
    parse_causelist,
)


class TestParseCauselist:
    def test_builds_document(self):
        text = (
            "HEADER INFO\n"
            "BEFORE:\n"
            "HON'BLE MR. JUSTICE A. SHARMA\n"
            "COURT NO 1\n"
            "----------------------------------------------------------------------\n"
            "WP(C)/483/2017\n"
            "Fatima v. State\n"
        )
        doc = parse_causelist(text, date(2026, 2, 18), "dl", "http://example.com/dl.pdf", 3)
        assert doc.list_date == date(2026, 2, 18)
        assert doc.list_type == "Daily List"
        assert doc.list_type_code == "dl"
        assert doc.pdf_url == "http://example.com/dl.pdf"
        assert doc.page_count == 3
        assert len(doc.courts) >= 1

    def test_unknown_type_code_used_as_is(self):
        doc = parse_causelist("some text", date(2026, 1, 1), "xx", "url", 1)
        assert doc.list_type == "xx"


class TestSplitIntoCourts:
    def test_single_court(self):
        text = (
            "HEADER\n"
            "BEFORE:\n"
            "HON'BLE MR. JUSTICE A. SHARMA\n"
            "COURT NO 1\n"
            "----------------------------------------------------------------------\n"
            "WP(C)/483/2017\n"
        )
        courts = _split_into_courts(text)
        assert len(courts) == 1
        assert courts[0].court_no == 1

    def test_multiple_courts(self):
        text = (
            "HEADER\n"
            "BEFORE:\n"
            "JUSTICE A\n"
            "COURT NO 1\n"
            "----------------------------------------------------------------------\n"
            "case data\n"
            "BEFORE:\n"
            "JUSTICE B\n"
            "COURT NO 2\n"
            "----------------------------------------------------------------------\n"
            "case data 2\n"
        )
        courts = _split_into_courts(text)
        assert len(courts) == 2
        assert courts[0].court_no == 1
        assert courts[1].court_no == 2

    def test_merges_same_court_no(self):
        text = (
            "HEADER\n"
            "BEFORE:\n"
            "JUSTICE A\n"
            "COURT NO 1\n"
            "----------------------------------------------------------------------\n"
            "WP(C)/1/2020\n"
            "BEFORE:\n"
            "JUSTICE A\n"
            "COURT NO 1\n"
            "----------------------------------------------------------------------\n"
            "WP(C)/2/2021\n"
        )
        courts = _split_into_courts(text)
        assert len(courts) == 1
        assert courts[0].court_no == 1

    def test_empty_text(self):
        courts = _split_into_courts("")
        assert courts == []

    def test_no_before_markers(self):
        courts = _split_into_courts("just some random text with no markers")
        assert courts == []

    def test_sorted_by_court_no(self):
        text = (
            "HEADER\n"
            "BEFORE:\n"
            "JUSTICE B\n"
            "COURT NO 3\n"
            "----------------------------------------------------------------------\n"
            "data\n"
            "BEFORE:\n"
            "JUSTICE A\n"
            "COURT NO 1\n"
            "----------------------------------------------------------------------\n"
            "data\n"
        )
        courts = _split_into_courts(text)
        assert [c.court_no for c in courts] == [1, 3]


class TestCourtSectionParsing:
    def test_extracts_judges(self):
        text = (
            "HON'BLE MR. JUSTICE A. SHARMA\n"
            "HON'BLE MR. JUSTICE B. DAS\n"
            "COURT NO 1  DIVISION BENCH\n"
            "----------------------------------------------------------------------\n"
            "case data\n"
        )
        court = _parse_court_section(text)
        assert court is not None
        assert len(court.judges) == 2
        assert "HON'BLE MR. JUSTICE A. SHARMA" in court.judges[0]

    def test_extracts_court_no(self):
        text = "JUSTICE X\nCOURT NO 5\n---\ndata\n"
        court = _parse_court_section(text)
        assert court is not None
        assert court.court_no == 5

    def test_division_bench(self):
        text = "JUSTICE A\nJUSTICE B\nCOURT NO 1 DIVISION BENCH\n---\ndata\n"
        court = _parse_court_section(text)
        assert court.bench_type == "Division Bench"

    def test_single_bench(self):
        text = "JUSTICE A\nCOURT NO 1 SINGLE BENCH\n---\ndata\n"
        court = _parse_court_section(text)
        assert court.bench_type == "Single Bench"

    def test_infers_bench_type_from_judge_count(self):
        text = "JUSTICE A\nJUSTICE B\nCOURT NO 1\n---\ndata\n"
        court = _parse_court_section(text)
        assert court.bench_type == "Division Bench"

    def test_returns_none_without_court_no(self):
        text = "JUSTICE A\nsome text without court number\n"
        court = _parse_court_section(text)
        assert court is None

    def test_counts_cases(self):
        text = (
            "JUSTICE A\n"
            "COURT NO 1\n"
            "----------------------------------------------------------------------\n"
            "WP(C)/483/2017\nFatima v. State\n"
            "Crl.A./429/2025\nRahim v. State\n"
        )
        court = _parse_court_section(text)
        assert court.case_count == 2


class TestExtractCategories:
    def test_defaults_to_general(self):
        cats = _extract_categories("line 1\nline 2\nline 3")
        assert "GENERAL" in cats
        assert "line 1" in cats["GENERAL"]

    def test_splits_on_headers(self):
        text = "pre-motion case\nMOTION\ncase 1\ncase 2\nHEARING\ncase 3"
        cats = _extract_categories(text)
        assert "GENERAL" in cats
        assert "MOTION" in cats
        assert "HEARING" in cats
        assert "case 1" in cats["MOTION"]
        assert "case 3" in cats["HEARING"]

    def test_empty_text(self):
        cats = _extract_categories("")
        assert "GENERAL" in cats


class TestCaseNumRegex:
    def test_wp_c(self):
        assert CASE_NUM_RE.search("WP(C)/483/2017")

    def test_crl_a(self):
        assert CASE_NUM_RE.search("Crl.A./429/2025")

    def test_mac(self):
        assert CASE_NUM_RE.search("MAC/123/2024")

    def test_wp_crl_with_trailing_dot(self):
        # "(Crl.)" — the dotted parenthetical form used in GHC lists.
        m = CASE_NUM_RE.search("W.P.(Crl.)/81/2025")
        assert m and m.group(0) == "W.P.(Crl.)/81/2025"

    def test_cont_cas_civil(self):
        m = CASE_NUM_RE.search("Cont.Cas(C)/641/2024")
        assert m and m.group(0) == "Cont.Cas(C)/641/2024"

    def test_cont_cas_criminal_with_dot(self):
        m = CASE_NUM_RE.search("Cont.Cas(Crl.)/12/2025")
        assert m and m.group(0) == "Cont.Cas(Crl.)/12/2025"

    def test_cs_original_side(self):
        # CS(OS) — original-side civil suit. The "(OS)" qualifier sits between
        # the "CS" type code and the first slash; without the optional
        # qualifier group these were invisible.
        m = CASE_NUM_RE.search("CS(OS)/1/2025")
        assert m and m.group(0) == "CS(OS)/1/2025"

    def test_cs_commercial(self):
        m = CASE_NUM_RE.search("CS(COMM)/5/2024")
        assert m and m.group(0) == "CS(COMM)/5/2024"

    def test_cs_original_side_spaced_slashes(self):
        # GHC lists sometimes pad the slashes; the tail tolerates whitespace.
        m = CASE_NUM_RE.search("CS(OS) / 1 / 2025")
        assert m and m.group(0) == "CS(OS) / 1 / 2025"

    def test_no_match(self):
        assert CASE_NUM_RE.search("not a case number") is None
