"""Command line: ``ghc-causelist parse <file.pdf|file.txt> --date YYYY-MM-DD --type dl --json``."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from .match import normalize_case_no, scan_causelist_for_cases
from .models import PDF_TYPES, CauseListDocument
from .parser import parse_causelist


def _read(path: Path) -> tuple[str, int]:
    data = path.read_bytes()
    if path.suffix.lower() == ".pdf" or data[:5] == b"%PDF-":
        from .extract import extract_text

        return extract_text(data)
    return data.decode("utf-8"), 0


def document_to_dict(doc: CauseListDocument, include_text: bool = False) -> dict:
    """A JSON-ready view of a parsed cause list."""
    courts = []
    for c in doc.courts:
        court = {
            "court_no": c.court_no,
            "bench_type": c.bench_type,
            "judges": c.judges_short,
            "case_count": c.case_count,
            "categories": sorted(c.categories),
        }
        if include_text:
            court["categories_text"] = c.categories
        courts.append(court)
    return {
        "list_date": doc.list_date.isoformat(),
        "list_type": doc.list_type,
        "list_type_code": doc.list_type_code,
        "page_count": doc.page_count,
        "total_cases": doc.total_cases,
        "courts": courts,
    }


def _cmd_parse(args: argparse.Namespace) -> int:
    path = Path(args.file)
    text, pages = _read(path)
    doc = parse_causelist(text, args.date, args.type, page_count=pages)
    out = document_to_dict(doc, include_text=args.text)
    if args.case:
        targets = {normalize_case_no(c) for c in args.case}
        found = scan_causelist_for_cases(doc, targets)
        out["matches"] = {
            case_no: [
                {
                    "court_no": m.court_no,
                    "bench_type": m.bench_type,
                    "judges": m.judges,
                    "category": m.category,
                    "item_no": m.item_no,
                }
                for m in hits
            ]
            for case_no, hits in sorted(found.items())
        }
        out["not_found"] = sorted(targets - found.keys())

    if args.json:
        json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
        return 0

    print(f"{out['list_type']} for {out['list_date']}: "
          f"{len(out['courts'])} courts, {out['total_cases']} case numbers")
    for c in out["courts"]:
        judges = "; ".join(c["judges"]) or "(no judge line)"
        print(f"  Court {c['court_no']:>2}  {c['bench_type']:<15} {c['case_count']:>3} cases  {judges}")
    for case_no, hits in out.get("matches", {}).items():
        for m in hits:
            item = f", item {m['item_no']}" if m["item_no"] is not None else ""
            print(f"  FOUND {case_no}: court {m['court_no']}, {m['category']}{item}")
    for case_no in out.get("not_found", []):
        print(f"  not listed: {case_no}")
    return 0


def _date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"expected YYYY-MM-DD, got {value!r}") from exc


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ghc-causelist",
        description="Parse a Gauhati High Court cause list (PDF or text) you already have.",
    )
    sub = p.add_subparsers(dest="command", required=True)
    parse = sub.add_parser("parse", help="parse a cause list into court sections")
    parse.add_argument("file", help="cause list as .pdf (needs the [pdf] extra) or .txt")
    parse.add_argument("--date", type=_date, default=date.today(),
                       help="date of the list, YYYY-MM-DD (default: today)")
    codes = ", ".join(f"{k}={v}" for k, v in PDF_TYPES.items())
    parse.add_argument("--type", default="dl", help=f"list type code ({codes}); default dl")
    parse.add_argument("--case", action="append", default=[], metavar="CASE_NO",
                       help="case number to look for, e.g. WP(C)/1234/2025; repeatable")
    parse.add_argument("--json", action="store_true", help="print JSON")
    parse.add_argument("--text", action="store_true",
                       help="with --json, include each category's raw text")
    parse.set_defaults(func=_cmd_parse)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (OSError, ImportError, UnicodeDecodeError) as exc:
        print(f"ghc-causelist: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
