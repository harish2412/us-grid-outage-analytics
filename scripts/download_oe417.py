"""Download the DOE-417 (OE-417) electric disturbance annual summaries for the study years.

Files are saved to data/raw/oe417/<year>/<year>_Annual_Summary.xls (.xlsx from 2024), from
DOE's reporting portal (D-054). The portal answers HTTP 200 with its web page for a file it
does not have, so each file must have the Excel signature and name its year in the title rows.

Usage:
    uv run python scripts/download_oe417.py
    uv run python scripts/download_oe417.py --years 2025
"""

from __future__ import annotations

import argparse
import io
from pathlib import Path

import openpyxl
import xlrd
from download_utils import PROJECT_ROOT, Downloader, load_config, run

SIGNATURES = {"xls": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "xlsx": b"PK\x03\x04"}


def read_summary_rows(path: Path, ext: str, max_rows: int | None = None) -> list[tuple]:
    """Rows of the first sheet as tuples of cell values, for .xls and .xlsx alike."""
    if ext == "xls":
        # xlrd prints container warnings to stdout. They do not affect the cells.
        book = xlrd.open_workbook(path, logfile=io.StringIO())
        sheet = book.sheet_by_index(0)
        count = sheet.nrows if max_rows is None else min(max_rows, sheet.nrows)
        return [tuple(sheet.row_values(i)) for i in range(count)]
    # A file handle, because openpyxl refuses names that do not end in .xlsx, such as .part files.
    with path.open("rb") as fh:
        book = openpyxl.load_workbook(fh, read_only=True, data_only=True)
        rows = list(book.worksheets[0].iter_rows(max_row=max_rows, values_only=True))
        book.close()
    return rows


def summary_check(year: int, ext: str):
    def check(path: Path) -> None:
        with path.open("rb") as fh:
            if fh.read(len(SIGNATURES[ext])) != SIGNATURES[ext]:
                raise ValueError(f"not an .{ext} workbook")
        title = " ".join(
            str(v) for row in read_summary_rows(path, ext, 6) for v in row if v
        )
        if str(year) not in title:
            raise ValueError(f"the title rows do not mention {year}")

    return check


def main() -> None:
    cfg = load_config()["sources"]
    oe = cfg["oe417"]
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--years", nargs="+", type=int, default=oe["years"])
    args = parser.parse_args()

    raw_dir = PROJECT_ROOT / oe["raw_dir"]
    dl = Downloader(
        raw_dir,
        cfg["download"],
        {
            "source": "DOE-417 electric emergency incident and disturbance annual summaries",
            "page_url": oe["page_url"],
        },
    )
    try:
        for year in sorted(args.years):
            ext = "xlsx" if year >= oe["xlsx_from_year"] else "xls"
            dl.get(
                oe["file_url"].format(year=year, ext=ext),
                raw_dir / str(year) / f"{year}_Annual_Summary.{ext}",
                summary_check(year, ext),
                oe["page_url"] + " (Annual Summaries, Excel)",
                f".{ext} signature and {year} in the title rows",
            )
    finally:
        dl.save_manifest()
    dl.summary()


if __name__ == "__main__":
    raise SystemExit(run(main))
