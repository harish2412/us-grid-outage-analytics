"""Shared download logic for the NOAA, NWS, EIA-861 and OE-417 download scripts.

Every file goes to <name>.part first and gets its final name only after it passes the
source's content check. Each source folder keeps a _manifest.json with the URL, size,
SHA-256 and times of every file, so later steps can prove which bytes they read.
"""

from __future__ import annotations

import hashlib
import json
import logging
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import requests
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_ROOT / "config" / "pipeline.yml"
USER_AGENT = "grid-outage-downloader/1.0"
MANIFEST_NAME = "_manifest.json"

log = logging.getLogger("download")


class ManualDownloadRequired(Exception):
    """Raised when a file cannot be downloaded or verified automatically."""

    def __init__(self, reason: str, instructions: str) -> None:
        super().__init__(reason)
        self.reason = reason
        self.instructions = instructions


def load_config() -> dict:
    with CONFIG_PATH.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def rel(path: Path) -> str:
    return path.relative_to(PROJECT_ROOT).as_posix()


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def manual_steps(url: str, target: Path, page: str, check: str) -> str:
    return (
        "Download this file by hand:\n"
        f"  url:      {url}\n"
        f"  listed on {page}\n"
        f"  save as:  {rel(target)}\n"
        f"Then rerun this script. It checks the file ({check}) and records it in the manifest."
    )


class Downloader:
    """Downloads, verifies and records the files of one source folder."""

    def __init__(self, raw_dir: Path, settings: dict, source: dict) -> None:
        self.raw_dir = raw_dir
        self.settings = settings
        self.source = source
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.manifest_path = raw_dir / MANIFEST_NAME
        self.files: dict[str, dict] = {}
        if self.manifest_path.exists():
            manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            self.files = manifest.get("files", {})
        self.counts = {"downloaded": 0, "skipped": 0, "verified": 0}

    def get(
        self,
        url: str,
        target: Path,
        verify: Callable[[Path], None],
        page: str,
        check: str,
    ) -> str:
        """Make sure target holds a verified copy of url. verify raises ValueError on bad content.

        Returns 'skipped' (already recorded, same bytes), 'verified' (placed by hand and
        accepted) or 'downloaded'.
        """
        key = target.relative_to(self.raw_dir).as_posix()
        entry = self.files.get(key)
        steps = manual_steps(url, target, page, check)
        if target.exists():
            sha = sha256_of(target)
            if entry and entry["sha256"] == sha:
                entry["verified_at"] = utc_now()
                return self._done("skipped", target)
            if entry:
                # Raw files are never edited, so different bytes mean something replaced the file.
                raise ManualDownloadRequired(
                    f"{rel(target)} changed since it was downloaded on {entry['downloaded_at']}.",
                    "Delete the file and rerun this script to download it again.",
                )
            try:
                verify(target)
            except ValueError as exc:
                raise ManualDownloadRequired(
                    f"{rel(target)} is not a valid file ({exc}).", steps
                ) from exc
            self._record(key, target, url, None, sha, "manual")
            return self._done("verified", target)

        target.parent.mkdir(parents=True, exist_ok=True)
        log.info("download  %s", rel(target))
        last_modified = self._fetch(url, target, verify, steps)
        self._record(key, target, url, last_modified, sha256_of(target), utc_now())
        return self._done("downloaded", target)

    def _fetch(
        self, url: str, target: Path, verify: Callable[[Path], None], steps: str
    ) -> str | None:
        part = target.with_name(target.name + ".part")
        attempts = self.settings["max_attempts"]
        error = ""
        for attempt in range(1, attempts + 1):
            try:
                with self.session.get(
                    url, stream=True, timeout=self.settings["timeout_seconds"]
                ) as response:
                    if response.status_code == 404:
                        raise ManualDownloadRequired(f"{url} returned 404.", steps)
                    response.raise_for_status()
                    expected = response.headers.get("Content-Length")
                    last_modified = response.headers.get("Last-Modified")
                    with part.open("wb") as fh:
                        for chunk in response.iter_content(chunk_size=1 << 20):
                            fh.write(chunk)
                    # Content-Length counts the bytes on the wire, which differ from the file
                    # size when the server compresses the transfer (weather.gov does).
                    received = response.raw.tell()
                if expected is not None and received != int(expected):
                    raise OSError(
                        f"incomplete, {received:,} of {int(expected):,} bytes"
                    )
                verify(part)
                part.replace(target)
                return last_modified
            except ValueError as exc:
                part.unlink(missing_ok=True)
                raise ManualDownloadRequired(
                    f"{url} did not return the expected file ({exc}).", steps
                ) from exc
            except (requests.RequestException, OSError) as exc:
                error = str(exc)
                if attempt < attempts:
                    wait = self.settings["backoff_seconds"] * attempt
                    log.warning(
                        "  attempt %d failed (%s), retrying in %ds", attempt, exc, wait
                    )
                    time.sleep(wait)
        part.unlink(missing_ok=True)
        raise ManualDownloadRequired(f"Could not download {url} ({error}).", steps)

    def _record(
        self,
        key: str,
        target: Path,
        url: str,
        last_modified: str | None,
        sha: str,
        downloaded_at: str,
    ) -> None:
        self.files[key] = {
            "url": url,
            "size_bytes": target.stat().st_size,
            "sha256": sha,
            "last_modified": last_modified,
            "downloaded_at": downloaded_at,
            "verified_at": utc_now(),
        }

    def _done(self, status: str, target: Path) -> str:
        self.counts[status] += 1
        if status != "downloaded":
            log.info("%-9s %s", status, rel(target))
        return status

    def save_manifest(self) -> None:
        manifest = {
            **self.source,
            "updated_at": utc_now(),
            "files": dict(sorted(self.files.items())),
        }
        self.manifest_path.write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )

    def summary(self) -> None:
        c = self.counts
        log.info(
            "\nsummary   %d downloaded, %d skipped, %d verified by hand",
            c["downloaded"],
            c["skipped"],
            c["verified"],
        )


def run(main: Callable[[], None]) -> int:
    """Run a download main function and turn a ManualDownloadRequired into exit code 1."""
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    try:
        main()
    except ManualDownloadRequired as exc:
        print(f"\nSTOPPED: {exc.reason}\n{exc.instructions}", file=sys.stderr)
        return 1
    return 0
