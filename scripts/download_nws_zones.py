"""Download the NWS zone-to-county correlation files in force during the study years.

Files are saved to data/raw/nws_zones/<year it took effect>/bp<ddmmyy>.dbx. The versions and
their start dates are listed in config/pipeline.yml (D-052). NWS publishes no checksums, so
every line must split into the 11 documented fields.

Usage:
    uv run python scripts/download_nws_zones.py
"""

from __future__ import annotations

from pathlib import Path

from download_utils import PROJECT_ROOT, Downloader, load_config, run


def correlation_check(field_count: int):
    def check(path: Path) -> None:
        lines = path.read_bytes().decode("latin-1").splitlines()
        if not lines:
            raise ValueError("empty file")
        bad = sum(1 for line in lines if line.count("|") != field_count - 1)
        if bad:
            raise ValueError(
                f"{bad:,} of {len(lines):,} lines do not have {field_count} fields"
            )

    return check


def main() -> None:
    cfg = load_config()["sources"]
    nws = cfg["nws_zones"]
    raw_dir = PROJECT_ROOT / nws["raw_dir"]
    check = correlation_check(len(nws["columns"]))
    dl = Downloader(
        raw_dir,
        cfg["download"],
        {"source": "NWS zone-county correlation files", "page_url": nws["page_url"]},
    )
    try:
        # YAML reads the unquoted start dates as dates.
        for name, effective in sorted(
            nws["versions"].items(), key=lambda item: item[1]
        ):
            dl.get(
                f"{nws['base_url']}/{name}.dbx",
                raw_dir / str(effective.year) / f"{name}.dbx",
                check,
                nws["page_url"],
                f"{len(nws['columns'])} pipe-delimited fields on every line",
            )
    finally:
        dl.save_manifest()
    dl.summary()


if __name__ == "__main__":
    raise SystemExit(run(main))
