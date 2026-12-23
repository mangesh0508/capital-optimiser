"""Paths, settings and a polite downloader shared by every step."""
import csv
import hashlib
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests
import yaml

ROOT = Path(__file__).resolve().parents[1]
RAW, CLEAN, REFERENCE = ROOT / "data/raw", ROOT / "data/clean", ROOT / "data/reference"
# The history replay (step 10) points these at a copy of the warehouse and a past date
WAREHOUSE = Path(os.environ.get("CAPOPT_WAREHOUSE", ROOT / "data/warehouse.duckdb"))
MANIFEST = RAW / "manifest.csv"


def load_config():
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    if os.environ.get("CAPOPT_AS_OF"):
        cfg["as_of"] = pd.Timestamp(os.environ["CAPOPT_AS_OF"]).date()
    return cfg


def download(name, url, refresh=False, tries=3, timeout=90):
    """Save `url` byte for byte as data/raw/<name>. Reuses the saved copy unless refresh=True."""
    path = RAW / name
    if path.exists() and not refresh:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, tries + 1):
        try:
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=timeout)
            r.raise_for_status()
            if not r.content:
                raise requests.RequestException("empty response")
            break
        except requests.RequestException as err:
            if attempt == tries:
                raise RuntimeError(f"{name}: download failed after {tries} tries: {err}") from err
            time.sleep(2 * attempt)
    path.write_bytes(r.content)
    return path


def write_manifest(sources):
    """Record where each raw file came from, when, and its fingerprint."""
    with MANIFEST.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["file", "source_url", "downloaded_utc", "bytes", "sha256"])
        for name, url in sources.items():
            p = RAW / name
            when = datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
            w.writerow([name, url, when, p.stat().st_size, hashlib.sha256(p.read_bytes()).hexdigest()])
