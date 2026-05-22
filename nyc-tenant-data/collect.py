#!/usr/bin/env python3
import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests
import yaml

BASE = Path(__file__).parent
RAW = BASE / "raw"
LOGS = BASE / "logs"

for p in [RAW, BASE / "processed", LOGS]:
    p.mkdir(parents=True, exist_ok=True)
for sub in ["pdf", "html", "csv", "json"]:
    (RAW / sub).mkdir(exist_ok=True)

ERRORS_LOG = LOGS / "errors.jsonl"
MANUAL_LOG = LOGS / "manual_required.txt"
USER_AGENT = "nyc-tenant-data-collector/1.0"
# Some government sites (nysenate.gov, nycourts.gov) block non-browser UAs.
# Sources can set browser_ua: true to use full browser headers instead.
BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/136.0.0.0 Safari/537.36"
)
BROWSER_HEADERS = {
    "User-Agent": BROWSER_UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
EXT_MAP = {"pdf": "pdf", "html": "html", "csv": "csv", "json": "json"}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def log_error(source_id: str, url: str, exc: Exception) -> None:
    rec = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "id": source_id,
        "url": url,
        "error": type(exc).__name__,
        "detail": str(exc),
    }
    with ERRORS_LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")


def write_meta(source: dict, data: bytes | None, http_status) -> tuple[Path, int]:
    source_id = source["id"]
    source_type = source["type"]
    ext = EXT_MAP.get(source_type, "bin")
    out_path = RAW / source_type / f"{source_id}.{ext}"
    meta_path = RAW / source_type / f"{source_id}.meta.yml"

    if data is not None:
        out_path.write_bytes(data)

    meta = {
        **{k: v for k, v in source.items() if k not in ("manual", "browser_ua")},
        "sha256": sha256_bytes(out_path.read_bytes()),
        "bytes": out_path.stat().st_size,
        "http_status": http_status,
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
    }
    meta_path.write_text(yaml.safe_dump(meta, sort_keys=False), encoding="utf-8")
    return out_path, meta["bytes"]


def download_source(source: dict, force: bool = False) -> str:
    source_id = source["id"]
    source_type = source["type"]
    url = source["url"]
    is_manual = source.get("manual", False)
    ext = EXT_MAP.get(source_type, "bin")
    out_path = RAW / source_type / f"{source_id}.{ext}"

    if is_manual:
        if out_path.exists():
            _, nb = write_meta(source, None, "manual")
            print(f"{source_id:<45} | manual | {nb} | ingested")
            return "ingested"
        msg = f"MANUAL REQUIRED: {source_id}\n  URL:    {url}\n  Target: {out_path}"
        print(msg)
        with MANUAL_LOG.open("a", encoding="utf-8") as fh:
            fh.write(msg + "\n\n")
        return "manual_missing"

    if out_path.exists() and not force:
        print(f"{source_id:<45} | (cached, skipped)")
        return "skipped"

    headers = BROWSER_HEADERS if source.get("browser_ua") else {"User-Agent": USER_AGENT}
    try:
        resp = requests.get(url, headers=headers, timeout=60)
        resp.raise_for_status()
    except (requests.HTTPError, requests.Timeout, requests.ConnectionError) as exc:
        log_error(source_id, url, exc)
        print(f"{source_id:<45} | {url} | - | FAIL")
        return "error"

    _, nb = write_meta(source, resp.content, resp.status_code)
    print(f"{source_id:<45} | {url} | {nb} | success")
    return "downloaded"


def main() -> None:
    parser = argparse.ArgumentParser(description="Download NYC tenant rights sources")
    parser.add_argument("--force", action="store_true", help="Re-download even if file exists")
    args = parser.parse_args()

    cfg = BASE / "sources.yml"
    if not cfg.exists():
        print(f"sources.yml not found in {BASE}")
        sys.exit(1)

    with cfg.open(encoding="utf-8") as fh:
        config = yaml.safe_load(fh)

    counts: dict[str, int] = {}
    for source in config.get("sources", []):
        status = download_source(source, force=args.force)
        counts[status] = counts.get(status, 0) + 1

    print(f"\nDone: {counts}")
    if counts.get("manual_missing"):
        print(f"Manual download list: {MANUAL_LOG}")
    if counts.get("error"):
        print(f"Error log: {ERRORS_LOG}")


if __name__ == "__main__":
    main()
