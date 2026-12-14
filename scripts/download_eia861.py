"""Download the EIA Form 861 annual zip files and extract the workbooks the project uses.

Files are saved to data/raw/eia861/<year>/f861<year>.zip, with the Reliability, Sales_Ult_Cust
and Service_Territory workbooks extracted next to each zip (D-053). EIA publishes no checksums,
so the zip must pass its own CRC test and contain every workbook listed in config.

Usage:
    uv run python scripts/download_eia861.py
    uv run python scripts/download_eia861.py --years 2025
"""

from __future__ import annotations

import argparse
import zipfile
import zlib
from pathlib import Path

import requests
from download_utils import (
    PROJECT_ROOT,
    Downloader,
    ManualDownloadRequired,
    load_config,
    log,
    rel,
    run,
)


def zip_members(path: Path, wanted: list[str]) -> dict[str, zipfile.ZipInfo]:
    """Map each wanted workbook name to its zip entry. Names are matched without case."""
    with zipfile.ZipFile(path) as zf:
        by_name = {Path(info.filename).name.lower(): info for info in zf.infolist()}
    return {name: by_name[name.lower()] for name in wanted if name.lower() in by_name}


def zip_check(wanted: list[str]):
    def check(path: Path) -> None:
        try:
            with zipfile.ZipFile(path) as zf:
                broken = zf.testzip()
        except zipfile.BadZipFile as exc:
            raise ValueError(f"not a zip file: {exc}") from exc
        if broken:
            raise ValueError(f"CRC error in {broken}")
        missing = set(wanted) - set(zip_members(path, wanted))
        if missing:
            raise ValueError(f"missing {', '.join(sorted(missing))}")

    return check


def crc32_of(path: Path) -> int:
    crc = 0
    with path.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            crc = zlib.crc32(chunk, crc)
    return crc


def extract(zip_path: Path, wanted: list[str]) -> None:
    with zipfile.ZipFile(zip_path) as zf:
        for name, info in zip_members(zip_path, wanted).items():
            target = zip_path.parent / name
            if (
                target.exists()
                and target.stat().st_size == info.file_size
                and crc32_of(target) == info.CRC
            ):
                log.info("skipped   %s", rel(target))
                continue
            part = target.with_name(target.name + ".part")
            part.write_bytes(zf.read(info))
            part.replace(target)
            log.info("extracted %s", rel(target))


def resolve_url(
    session: requests.Session, patterns: list[str], year: int, timeout: int
) -> str | None:
    """First URL pattern that the server answers for this year."""
    for pattern in patterns:
        url = pattern.format(year=year)
        try:
            if (
                session.head(url, timeout=timeout, allow_redirects=True).status_code
                == 200
            ):
                return url
        except requests.RequestException:
            continue
    return None


def main() -> None:
    cfg = load_config()["sources"]
    eia = cfg["eia861"]
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--years", nargs="+", type=int, default=eia["years"])
    args = parser.parse_args()

    raw_dir = PROJECT_ROOT / eia["raw_dir"]
    dl = Downloader(
        raw_dir,
        cfg["download"],
        {"source": "EIA Form 861 annual files", "page_url": eia["page_url"]},
    )
    try:
        for year in sorted(args.years):
            wanted = [m.format(year=year) for m in eia["members"]]
            target = raw_dir / str(year) / f"f861{year}.zip"
            recorded = dl.files.get(target.relative_to(raw_dir).as_posix())
            if recorded:
                url = recorded["url"]
            else:
                url = resolve_url(
                    dl.session,
                    eia["url_patterns"],
                    year,
                    cfg["download"]["timeout_seconds"],
                )
            if url is None and target.exists():
                # Placed by hand while EIA was unreachable. The page stands in for the URL.
                url = eia["page_url"]
            if url is None:
                tried = "\n".join(
                    "  " + p.format(year=year) for p in eia["url_patterns"]
                )
                raise ManualDownloadRequired(
                    f"EIA does not serve the {year} zip at any known address.",
                    f"Tried:\n{tried}\nFind the {year} zip on {eia['page_url']} and save it as "
                    f"{rel(target)}, then rerun this script.",
                )
            dl.get(
                url,
                target,
                zip_check(wanted),
                eia["page_url"],
                "zip CRC test and the workbooks " + ", ".join(wanted),
            )
            extract(target, wanted)
    finally:
        dl.save_manifest()
    dl.summary()


if __name__ == "__main__":
    raise SystemExit(run(main))
