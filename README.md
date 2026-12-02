# ghc-causelist-parser

Parse a Gauhati High Court cause list (PDF or extracted text) into court sections with their
judges, bench type, case categories and case numbers, and find given case numbers in it.

From the team behind [openkanoon.com](https://openkanoon.com).

```text
$ ghc-causelist parse tests/fixtures/synthetic_daily_list.pdf --date 2026-01-12 \
      --case 'WP(C)/1234/2025' --case 'wp(c) / 2001 / 2025' --case 'RSA/1/1999'
Daily List for 2026-01-12: 3 courts, 11 case numbers
  Court  1  Division Bench    4 cases  THE CHIEF JUSTICE ARUNA VERMA; MR. JUSTICE KAMAL HAZARIKA
  Court  4  Single Bench      4 cases  MRS. JUSTICE MEERA BORA
  Court  7  Single Bench      3 cases  MR. JUSTICE RAVI PATHAK
  FOUND WP(C)/1234/2025: court 1, MOTION, item 1
  FOUND WP(C)/2001/2025: court 4, FOR ORDERS, item 4
  not listed: RSA/1/1999
```

(Every name in that output is invented; see [What is synthetic](#what-is-synthetic).)

## What a cause list is

A cause list is the court's published schedule of which cases each bench will take up on a
given day. The Gauhati High Court publishes its lists as PDFs: for each court room, a
`BEFORE:` block names the judge or judges and the court number, then the cases follow in
numbered items, grouped under headers such as `MOTION`, `ADMISSION`, `FOR ORDERS` or
`HEARING`. Advocates read it every evening to see whether, where and when their matters are
listed. Doing that by eye across a 100-page list is slow and easy to get wrong; this package
does the locating part.

The package works on a file you already have. It downloads nothing and makes no network calls.

## Install

```sh
pip install 'ghc-causelist-parser[pdf]'   # PDF and text input (adds PyMuPDF)
pip install ghc-causelist-parser          # text input only, zero dependencies
```

Until it is on PyPI, install from a checkout:

```sh
git clone https://github.com/Kaamchor-Solutions/ghc-causelist-parser
cd ghc-causelist-parser
uv venv && uv pip install -e '.[pdf,dev]'   # or: python -m venv .venv && pip install -e '.[pdf,dev]'
pytest
```

Python 3.11 or newer.

## Command line

```sh
ghc-causelist parse <file.pdf|file.txt> --date YYYY-MM-DD --type dl --json [--case CASE_NO ...] [--text]
```

- `--date` is the date the list is for (default: today). The parser does not read it from the file.
- `--type` is the list type code (below). Default `dl`.
- `--case` looks for a case number; repeat it for several. Spacing and case do not matter.
- `--json` prints JSON; `--text` adds each category's raw text to it.

## List type codes

| Code | List |
|---|---|
| `dl` | Daily List |
| `sl` | Supplementary List |
| `lz` | Lawazima |
| `no` | Notices |
| `hl` | Holiday List |

These are the keys of `ghc_causelist.PDF_TYPES`. An unknown code is kept as given.

## Output shape

`ghc-causelist parse … --json --case 'WP(C)/1234/2025'` prints:

```json
{
  "list_date": "2026-01-12",
  "list_type": "Daily List",
  "list_type_code": "dl",
  "page_count": 3,
  "total_cases": 11,
  "courts": [
    {
      "court_no": 1,
      "bench_type": "Division Bench",
      "judges": ["THE CHIEF JUSTICE ARUNA VERMA", "MR. JUSTICE KAMAL HAZARIKA"],
      "case_count": 4,
      "categories": ["HEARING", "MOTION"]
    }
  ],
  "matches": {
    "WP(C)/1234/2025": [
      {
        "court_no": 1,
        "bench_type": "Division Bench",
        "judges": ["THE CHIEF JUSTICE ARUNA VERMA", "MR. JUSTICE KAMAL HAZARIKA"],
        "category": "MOTION",
        "item_no": 1
      }
    ]
  },
  "not_found": []
}
```

`page_count` is 0 for text input. `matches` and `not_found` appear only with `--case`.

## Python API

```python
from datetime import date
from ghc_causelist import extract_text, parse_causelist, scan_causelist_for_cases, normalize_case_no

with open("daily_list.pdf", "rb") as f:
    text, pages = extract_text(f.read())          # needs the [pdf] extra

doc = parse_causelist(text, date(2026, 1, 12), "dl", page_count=pages)
for court in doc.courts:                           # CourtSection, sorted by court_no
    print(court.court_no, court.bench_type, court.judges_short, court.case_count)
    for category, block in court.categories.items():   # e.g. "MOTION" -> raw text
        ...

hits = scan_causelist_for_cases(doc, {normalize_case_no("WP(C) / 1234 / 2025")})
for case_no, matches in hits.items():              # CaseMatch: court_no, judges, category, item_no
    ...

doc.search("tea workers")                          # (court, surrounding lines) pairs
```

Public names: `parse_causelist`, `extract_text`, `scan_causelist_for_cases`,
`normalize_case_no`, the dataclasses `CauseListDocument`, `CourtSection`, `CaseMatch`, and
`PDF_TYPES`, `CASE_NUM_RE`, `CATEGORY_HEADERS`.

## Honest limits

- **Cases are counted and located, not parsed into per-case records.** A case number is found
  by regular expression (`CASE_NUM_RE`). The parser does not split the list into one record
  per case with parties, advocates and prayers; it gives you each court's text, cut into
  categories, and where a given case number sits in it (court, category, item number).
- `case_count` is the number of case-number matches in a court's text, so a case listed
  `WITH` another (an I.A., a connected matter) counts separately.
- Court sections are found by the `BEFORE:` and `COURT NO` lines, and categories by an
  exact-match list of headers (`CATEGORY_HEADERS`). A list whose layout differs, or a header
  not in that list, ends up inside the neighbouring category.
- Case types outside `CASE_NUM_RE` are not seen. The common Gauhati High Court types are
  covered (`WP(C)`, `W.P.(Crl.)`, `WA`, `Crl.A.`, `Crl.Pet.`, `MAC`, `RSA`, `PIL`,
  `Cont.Cas(C)`, `CS(OS)`, `I.A.(Civil)` and others); add a test when you find a miss.
- `item_no` comes from the serial number next to the case number. A case listed under `WITH`
  has none and gets `None`.
- PDF text comes from PyMuPDF. A scanned (image-only) PDF has no text layer; OCR it first.
- The list date and type are what you pass in. They are not read from the document.

## What is synthetic

`tests/fixtures/synthetic_daily_list.txt` is an invented cause list written in the court's
layout. Every judge, advocate, party and case number in it, and in the tests, is made up; any
resemblance to a real person or case is coincidence. `scripts/make_fixture_pdf.py` renders it
to `tests/fixtures/synthetic_daily_list.pdf` so the PDF path is tested end to end. No real
cause list is included.

## Who builds this

Built by [Kaamchor](https://bekaamchor.com/?utm_source=github&utm_medium=readme&utm_campaign=ghc-causelist-parser),
a small team that connects the tools a business already uses to AI, with a person keeping the
final say. If this looks like a problem you have,
[book a free 30-minute call](https://bekaamchor.com/contact?utm_source=github&utm_medium=readme&utm_campaign=ghc-causelist-parser)
or write to [hello@bekaamchor.com](mailto:hello@bekaamchor.com).
More: [demos](https://github.com/Kaamchor-Solutions/demos) ·
[all Kaamchor repos](https://github.com/Kaamchor-Solutions).

## License

MIT. See [LICENSE](LICENSE).
