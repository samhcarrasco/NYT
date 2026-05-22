#!/usr/bin/env python3
import hashlib
import sys
from pathlib import Path

import yaml

BASE = Path(__file__).parent
RAW = BASE / "raw"
EXT_MAP = {"pdf": "pdf", "html": "html", "csv": "csv", "json": "json"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    metas = sorted(RAW.rglob("*.meta.yml"))
    if not metas:
        print("No *.meta.yml files found. Run collect.py first.")
        sys.exit(0)

    col_id = 45
    col_type = 6
    col_bytes = 12
    col_match = 12
    hdr = f"{'id':<{col_id}} {'type':<{col_type}} {'bytes':>{col_bytes}} {'sha256_match':<{col_match}} downloaded_at"
    sep = "-" * (col_id + col_type + col_bytes + col_match + 50)
    print(hdr)
    print(sep)

    fail = False

    for mp in metas:
        with mp.open(encoding="utf-8") as fh:
            m = yaml.safe_load(fh)

        sid = m.get("id", mp.stem)
        stype = m.get("type", "?")
        ext = EXT_MAP.get(stype, "bin")
        dp = mp.parent / f"{sid}.{ext}"
        dat = m.get("downloaded_at", "n/a")
        nb = m.get("bytes", 0)

        if not dp.exists():
            print(f"{sid:<{col_id}} {stype:<{col_type}} {nb:>{col_bytes}} {'MISSING':<{col_match}} {dat}")
            fail = True
            continue

        ok = sha256_file(dp) == m.get("sha256", "")
        if not ok:
            fail = True
        match_str = "OK" if ok else "MISMATCH"
        print(f"{sid:<{col_id}} {stype:<{col_type}} {nb:>{col_bytes}} {match_str:<{col_match}} {dat}")

    print(sep)
    if fail:
        print("FAIL: one or more files missing or sha256 mismatch.")
        sys.exit(1)
    print("OK: all files verified.")
    sys.exit(0)


if __name__ == "__main__":
    main()
