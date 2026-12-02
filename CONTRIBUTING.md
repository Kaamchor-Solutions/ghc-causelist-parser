# Contributing

Issues and pull requests are welcome.

```sh
uv venv && uv pip install -e '.[dev,pdf]'
pytest
```

- Keep text parsing free of third-party dependencies; PyMuPDF stays behind the `[pdf]` extra.
- Test data must be invented. Do not commit real cause lists or real names of parties or advocates.
- If you change `tests/fixtures/synthetic_daily_list.txt`, regenerate the PDF with
  `python scripts/make_fixture_pdf.py` and commit both.
