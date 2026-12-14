"""Download the NOAA Storm Events "details" files for the study years.

Files are saved to data/raw/noaa_storms/<year>/StormEvents_details-ftp_v1.0_d<year>_c<created>.csv.gz.
The creation date of each year is pinned in config/pipeline.yml (D-051). NCEI publishes no
checksums, so each file must un-gzip completely and carry the expected header.

Usage:
    uv run python scripts/download_noaa_storms.py
    uv run python scripts/download_noaa_storms.py --years 2024
"""

from __future__ import annotations

import argparse
import gzip
import re
import zlib
from pathlib import Path

import requests
from download_utils import (
    PROJECT_ROOT,
    Downloader,
    ManualDownloadRequired,
    load_config,
    log,
    run,
)

REQUIRED_COLUMNS = {
    "BEGIN_YEARMONTH",
    "BEGIN_DAY",
    "BEGIN_TIME",
    "EVENT_ID",
    "STATE_FIPS",
    "CZ_TYPE",
    "CZ_FIPS",
    "CZ_TIMEZONE",
    "EVENT_TYPE",
    "BEGIN_DATE_TIME",
    "END_DATE_TIME",
}


def check_details_file(path: Path) -> None:
    try:
        with gzip.open(path, "rb") as fh:
            header = fh.readline().decode("ascii").strip()
            # Reading to the end makes gzip check its CRC, which catches a truncated file.
            data_bytes = sum(
                len(chunk) for chunk in iter(lambda: fh.read(1 << 20), b"")
            )
    except (OSError, EOFError, UnicodeDecodeError, zlib.error) as exc:
        raise ValueError(f"not a complete gzip CSV: {exc}") from exc
    columns = {name.strip('"') for name in header.split(",")}
    missing = REQUIRED_COLUMNS - columns
    if missing:
        raise ValueError(f"header lacks {', '.join(sorted(missing))}")
    if data_bytes == 0:
        raise ValueError("no data rows")


def listed_versions(
    session: requests.Session, url: str, timeout: int
) -> dict[int, list[str]]:
    """Creation dates of the details files in the NCEI folder, by data year."""
    response = session.get(url, timeout=timeout)
    response.raise_for_status()
    found: dict[int, set[str]] = {}
    for year, created in re.findall(
        r"StormEvents_details-ftp_v1\.0_d(\d{4})_c(\d{8})\.csv\.gz", response.text
    ):
        found.setdefault(int(year), set()).add(created)
    return {year: sorted(dates) for year, dates in found.items()}


def main() -> None:
    cfg = load_config()["sources"]
    noaa = cfg["noaa_storms"]
    pinned = {int(year): str(created) for year, created in noaa["created"].items()}
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--years", nargs="+", type=int, default=sorted(pinned))
    args = parser.parse_args()

    unknown = [year for year in args.years if year not in pinned]
    if unknown:
        raise ManualDownloadRequired(
            f"No pinned creation date for {', '.join(map(str, unknown))}.",
            f"Pick one from {noaa['listing_url']}, add it under sources.noaa_storms.created "
            "in config/pipeline.yml and log the choice in docs/decisions.md.",
        )

    raw_dir = PROJECT_ROOT / noaa["raw_dir"]
    dl = Downloader(
        raw_dir,
        cfg["download"],
        {
            "source": "NOAA NCEI Storm Events Database, details files",
            "listing_url": noaa["listing_url"],
        },
    )
    try:
        listing = listed_versions(
            dl.session, noaa["listing_url"], cfg["download"]["timeout_seconds"]
        )
    except requests.RequestException as exc:
        log.warning(
            "Could not read the NCEI listing (%s). Only local files can be checked.",
            exc,
        )
        listing = None

    try:
        for year in sorted(args.years):
            name = noaa["file_pattern"].format(year=year, created=pinned[year])
            target = raw_dir / str(year) / name
            if listing is not None:
                available = listing.get(year, [])
                newer = [c for c in available if c > pinned[year]]
                if newer:
                    log.info(
                        "note      %d has a newer file on NCEI (c%s). Pinned c%s is kept.",
                        year,
                        newer[-1],
                        pinned[year],
                    )
                if pinned[year] not in available and not target.exists():
                    raise ManualDownloadRequired(
                        f"NCEI no longer lists {name}.",
                        f"Files listed for {year}: {', '.join('c' + c for c in available) or 'none'}. "
                        "Pin one of them under sources.noaa_storms.created in config/pipeline.yml "
                        "and log the change in docs/decisions.md.",
                    )
            dl.get(
                noaa["listing_url"] + name,
                target,
                check_details_file,
                noaa["listing_url"],
                "complete gzip and the Storm Events header",
            )
    finally:
        dl.save_manifest()
    dl.summary()


if __name__ == "__main__":
    raise SystemExit(run(main))
