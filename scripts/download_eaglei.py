"""Download EAGLE-I county outage files and metadata from a pinned Figshare version.

Files are saved to:
    data/raw/eaglei/<year>/eaglei_outages_<year>.csv
    data/raw/eaglei/metadata/<metadata file>

Every file is checked against the MD5 published by Figshare. Files that already
exist with a matching checksum are skipped, and interrupted downloads resume
from a <name>.part file. All settings come from config/pipeline.yml.

Usage:
    uv run python scripts/download_eaglei.py
    uv run python scripts/download_eaglei.py --years 2025
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import shutil
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import requests
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_ROOT / "config" / "pipeline.yml"
USER_AGENT = "eaglei-downloader/1.0"
MANIFEST_NAME = "_manifest.json"

log = logging.getLogger("download_eaglei")


@dataclass(frozen=True)
class RemoteFile:
    """One file listed in the pinned Figshare version."""

    file_id: int
    name: str
    size: int
    md5: str
    url: str


@dataclass(frozen=True)
class DownloadJob:
    """A remote file and the local path it should be saved to."""

    remote: RemoteFile
    target: Path


class ManualDownloadRequired(Exception):
    """Raised when a file cannot be downloaded automatically."""

    def __init__(self, reason: str, instructions: str) -> None:
        super().__init__(reason)
        self.reason = reason
        self.instructions = instructions


def load_config() -> dict:
    with CONFIG_PATH.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)["eaglei"]


def rel(path: Path) -> str:
    """Project-relative path with forward slashes, for consistent logs on any OS."""
    return path.relative_to(PROJECT_ROOT).as_posix()


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def article_page_url(cfg: dict) -> str:
    return f"https://figshare.com/articles/dataset/{cfg['figshare_article_id']}/{cfg['figshare_version']}"


def fetch_file_list(
    session: requests.Session, cfg: dict
) -> tuple[dict[str, RemoteFile], dict]:
    """Return the files of the pinned Figshare version, keyed by file name."""
    url = (
        f"{cfg['figshare_api_base']}/articles/{cfg['figshare_article_id']}"
        f"/versions/{cfg['figshare_version']}"
    )
    timeout = cfg["download"]["timeout_seconds"]
    try:
        response = session.get(url, timeout=timeout)
        response.raise_for_status()
        article = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise ManualDownloadRequired(
            f"Could not read the Figshare file list ({exc}).",
            f"Open {article_page_url(cfg)} in a browser and download the files by hand "
            f"into {cfg['raw_dir']}/<year>/ and {cfg['raw_dir']}/metadata/.",
        ) from exc

    if article.get("version") != cfg["figshare_version"]:
        raise ManualDownloadRequired(
            f"Figshare returned version {article.get('version')}, expected {cfg['figshare_version']}.",
            f"Check {article_page_url(cfg)} and confirm which version to pin in config/pipeline.yml.",
        )

    files = {
        f["name"]: RemoteFile(
            file_id=f["id"],
            name=f["name"],
            size=f["size"],
            md5=f["supplied_md5"] or f["computed_md5"],
            url=f["download_url"],
        )
        for f in article["files"]
    }
    source = {
        "source": "DOE / ORNL EAGLE-I recorded electricity outages",
        "figshare_article_id": cfg["figshare_article_id"],
        "figshare_version": cfg["figshare_version"],
        "doi": article.get("doi"),
        "license": (article.get("license") or {}).get("name"),
        "api_url": url,
    }
    return files, source


def build_jobs(
    files: dict[str, RemoteFile], years: list[int], cfg: dict
) -> list[DownloadJob]:
    """Map requested years and metadata files to local target paths."""
    raw_dir = PROJECT_ROOT / cfg["raw_dir"]
    wanted: list[tuple[str, Path]] = []
    for year in years:
        name = cfg["outage_file_pattern"].format(year=year)
        wanted.append((name, raw_dir / str(year) / name))
    for name in cfg["metadata_files"]:
        wanted.append((name, raw_dir / "metadata" / name))

    missing = [name for name, _ in wanted if name not in files]
    if missing:
        raise ManualDownloadRequired(
            f"Not in Figshare article {cfg['figshare_article_id']} version "
            f"{cfg['figshare_version']}: {', '.join(missing)}.",
            f"Check {article_page_url(cfg)} for these files. If a newer version has them, "
            "update figshare_version in config/pipeline.yml and log the change in "
            "docs/decisions.md; otherwise download each file by hand and save it as "
            + "; ".join(
                target.relative_to(PROJECT_ROOT).as_posix()
                for name, target in wanted
                if name in missing
            )
            + ".",
        )
    return [DownloadJob(files[name], target) for name, target in wanted]


def md5_of(path: Path, chunk_size: int) -> str:
    digest = hashlib.md5()
    with path.open("rb") as fh:
        while chunk := fh.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def manual_instructions(job: DownloadJob) -> str:
    r = job.remote
    return (
        f"Download this file by hand:\n"
        f"  file:         {r.name}\n"
        f"  url:          {r.url}\n"
        f"  save as:      {job.target}\n"
        f"  size (bytes): {r.size:,}\n"
        f"  md5:          {r.md5}\n"
        f"Then rerun this script; it will verify the checksum and continue."
    )


def replace_with_retry(src: Path, dst: Path, attempts: int = 5) -> None:
    """Rename src to dst, retrying when Windows briefly locks the file (e.g. antivirus)."""
    for attempt in range(1, attempts + 1):
        try:
            src.replace(dst)
            return
        except PermissionError:
            if attempt == attempts:
                raise
            time.sleep(attempt)


def stream_to_part(
    session: requests.Session, job: DownloadJob, part: Path, cfg: dict
) -> None:
    """Append the missing bytes of a file to its .part file, resuming when possible."""
    dl = cfg["download"]
    chunk_size = dl["chunk_size_mb"] * 1024 * 1024
    existing = part.stat().st_size if part.exists() else 0
    headers = {"Range": f"bytes={existing}-"} if existing else {}
    if existing:
        log.info(
            "  resuming %s from %s of %s bytes",
            job.remote.name,
            f"{existing:,}",
            f"{job.remote.size:,}",
        )

    with session.get(
        job.remote.url, headers=headers, stream=True, timeout=dl["timeout_seconds"]
    ) as response:
        if response.status_code == 416:
            # The server says the requested range is invalid: start the file again.
            part.unlink()
            raise OSError("server rejected the resume range; restarting from zero")
        response.raise_for_status()
        if existing and response.status_code != 206:
            log.info(
                "  server ignored the resume request; restarting %s from zero",
                job.remote.name,
            )
            existing = 0

        written = existing
        next_report = 10
        with part.open("ab" if existing else "wb") as fh:
            for chunk in response.iter_content(chunk_size=chunk_size):
                fh.write(chunk)
                written += len(chunk)
                percent = written * 100 // max(job.remote.size, 1)
                if job.remote.size > 50_000_000 and percent >= next_report:
                    log.info("  %s: %d%%", job.remote.name, percent)
                    next_report = (percent // 10 + 1) * 10


def download_file(session: requests.Session, job: DownloadJob, cfg: dict) -> str:
    """Download one file and return 'skipped' or 'downloaded'."""
    dl = cfg["download"]
    chunk_size = dl["chunk_size_mb"] * 1024 * 1024
    remote, target = job.remote, job.target
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")

    if target.exists():
        if (
            target.stat().st_size == remote.size
            and md5_of(target, chunk_size) == remote.md5
        ):
            log.info("skip      %s (checksum OK)", rel(target))
            return "skipped"
        # Final names are only written after a checksum match, so a mismatch means corruption.
        log.warning("corrupt   %s: checksum mismatch, downloading again", rel(target))
        target.unlink()

    log.info("download  %s (%.1f MB)", rel(target), remote.size / 1e6)
    checksum_failures = 0
    for attempt in range(1, dl["max_attempts"] + 1):
        try:
            if part.exists() and part.stat().st_size > remote.size:
                part.unlink()
            if not part.exists() or part.stat().st_size < remote.size:
                stream_to_part(session, job, part, cfg)

            size = part.stat().st_size
            if size != remote.size:
                raise OSError(f"incomplete download: {size:,} of {remote.size:,} bytes")

            actual_md5 = md5_of(part, chunk_size)
            if actual_md5 != remote.md5:
                part.unlink()
                checksum_failures += 1
                if checksum_failures >= dl["max_checksum_failures"]:
                    break
                log.warning(
                    "  checksum mismatch (got %s, expected %s); downloading again",
                    actual_md5,
                    remote.md5,
                )
                continue

            replace_with_retry(part, target)
            log.info("  done, checksum OK")
            return "downloaded"
        except (requests.RequestException, OSError) as exc:
            if attempt == dl["max_attempts"]:
                break
            wait = dl["backoff_seconds"] * attempt
            log.warning("  attempt %d failed (%s); retrying in %ds", attempt, exc, wait)
            time.sleep(wait)

    raise ManualDownloadRequired(
        f"Could not download {remote.name} automatically.", manual_instructions(job)
    )


def check_disk_space(jobs: list[DownloadJob], cfg: dict) -> None:
    """Stop early if the files still to download would not fit on disk."""
    needed = 0
    for job in jobs:
        if job.target.exists():
            continue
        part = job.target.with_name(job.target.name + ".part")
        needed += job.remote.size - (part.stat().st_size if part.exists() else 0)
    raw_dir = PROJECT_ROOT / cfg["raw_dir"]
    raw_dir.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(raw_dir).free
    required = needed + cfg["download"]["min_free_disk_gb"] * 1024**3
    if free < required:
        sys.exit(
            f"Not enough disk space: {needed / 1e9:.1f} GB to download plus "
            f"{cfg['download']['min_free_disk_gb']} GB margin, but only {free / 1e9:.1f} GB free."
        )
    log.info("disk      %.2f GB to download, %.1f GB free", needed / 1e9, free / 1e9)


def update_manifest(
    manifest_path: Path, source: dict, results: list[tuple[DownloadJob, str, str]]
) -> None:
    """Record the source version and every verified file in the manifest.

    Each result carries the UTC time its file finished downloading or verifying.
    """
    manifest = {"files": {}}
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest.update(source)
    manifest["updated_at"] = utc_now()
    for job, status, finished_at in results:
        key = job.target.relative_to(manifest_path.parent).as_posix()
        previous = manifest["files"].get(key, {})
        manifest["files"][key] = {
            "figshare_file_id": job.remote.file_id,
            "name": job.remote.name,
            "size_bytes": job.remote.size,
            "md5": job.remote.md5,
            "downloaded_at": finished_at
            if status == "downloaded"
            else previous.get("downloaded_at", finished_at),
            "verified_at": finished_at,
        }
    manifest["files"] = dict(sorted(manifest["files"].items()))
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def list_files(raw_dir: Path) -> None:
    files = sorted(p for p in raw_dir.rglob("*") if p.is_file())
    total = sum(p.stat().st_size for p in files)
    print(f"\nFiles in {raw_dir.relative_to(PROJECT_ROOT).as_posix()}/:")
    for p in files:
        print(
            f"  {p.relative_to(raw_dir).as_posix():45} {p.stat().st_size / 1e6:>10,.2f} MB"
        )
    print(f"  {'total':45} {total / 1e6:>10,.2f} MB ({len(files)} files)")


def parse_args(default_years: list[int]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--years",
        nargs="+",
        type=int,
        default=default_years,
        help=f"years to download (default from config: {' '.join(map(str, default_years))})",
    )
    return parser.parse_args()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    cfg = load_config()
    args = parse_args(cfg["years"])
    years = sorted(set(args.years))
    raw_dir = PROJECT_ROOT / cfg["raw_dir"]

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    results: list[tuple[DownloadJob, str, str]] = []
    source: dict = {}
    try:
        files, source = fetch_file_list(session, cfg)
        log.info(
            "source    Figshare article %s, version %s (%d files listed)",
            cfg["figshare_article_id"],
            cfg["figshare_version"],
            len(files),
        )
        jobs = build_jobs(files, years, cfg)
        check_disk_space(jobs, cfg)
        for job in jobs:
            status = download_file(session, job, cfg)
            results.append((job, status, utc_now()))
    except ManualDownloadRequired as exc:
        print(f"\nSTOPPED: {exc.reason}\n{exc.instructions}", file=sys.stderr)
        return 1
    finally:
        if results:
            update_manifest(raw_dir / MANIFEST_NAME, source, results)

    downloaded = sum(1 for _, s, _ in results if s == "downloaded")
    log.info(
        "\nsummary   %d downloaded, %d skipped", downloaded, len(results) - downloaded
    )
    list_files(raw_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
