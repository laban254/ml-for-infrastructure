#!/usr/bin/env python3
"""
Fetch the small sample datasets used by the notebooks.

Only scikit-learn's bundled datasets are supported (no network needed). Each one is
written to data/<name>.csv and its SHA-256 is recorded in data/MANIFEST.json, so
--verify detects later corruption or edits.

Usage:
    python fetch_data.py --quick                 # 100-row stratified-ish samples
    python fetch_data.py --full                  # complete datasets
    python fetch_data.py --full --dataset wine   # just one dataset
    python fetch_data.py --verify                # re-hash files against the manifest
    python fetch_data.py --status                # what is on disk
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

DATA_DIR = Path("data")
MANIFEST = DATA_DIR / "MANIFEST.json"
QUICK_ROWS = 100
SEED = 42

DATASETS = ("iris", "digits", "wine", "breast_cancer")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_manifest() -> dict:
    return json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}


def build_frame(name: str, mode: str):
    """Return the requested dataset as a DataFrame with a `target` column."""
    from sklearn import datasets

    loader = getattr(datasets, f"load_{name}")
    frame = loader(as_frame=True).frame
    if mode == "quick" and len(frame) > QUICK_ROWS:
        # Deterministic random sample (the first 100 rows of iris are only 2 classes).
        frame = frame.sample(n=QUICK_ROWS, random_state=SEED).sort_index()
    return frame


def fetch(names, mode: str) -> None:
    DATA_DIR.mkdir(exist_ok=True)
    manifest = load_manifest()
    for name in names:
        frame = build_frame(name, mode)
        path = DATA_DIR / f"{name}.csv"
        frame.to_csv(path, index=False)
        manifest[name] = {"mode": mode, "rows": len(frame), "sha256": sha256_file(path)}
        print(f"  {name}: {len(frame)} rows -> {path}")
    MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


def verify() -> bool:
    manifest = load_manifest()
    if not manifest:
        print("No manifest found. Run --quick or --full first.")
        return False
    ok = True
    for name, meta in sorted(manifest.items()):
        path = DATA_DIR / f"{name}.csv"
        if not path.exists():
            print(f"  MISSING   {name}")
            ok = False
        elif sha256_file(path) != meta["sha256"]:
            print(f"  CORRUPTED {name}")
            ok = False
        else:
            print(f"  ok        {name} ({meta['mode']}, {meta['rows']} rows)")
    return ok


def status() -> None:
    manifest = load_manifest()
    for name in DATASETS:
        meta = manifest.get(name)
        present = (DATA_DIR / f"{name}.csv").exists()
        label = f"{meta['mode']}, {meta['rows']} rows" if meta and present else "not fetched"
        print(f"  {name:14s} {label}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--quick", action="store_true", help="fetch small samples")
    group.add_argument("--full", action="store_true", help="fetch complete datasets")
    group.add_argument("--verify", action="store_true", help="verify files against the manifest")
    group.add_argument("--status", action="store_true", help="show what is on disk")
    parser.add_argument("--dataset", choices=DATASETS, help="limit to one dataset")
    args = parser.parse_args(argv)

    if args.verify:
        return 0 if verify() else 1
    if args.status:
        status()
        return 0
    fetch([args.dataset] if args.dataset else DATASETS, "quick" if args.quick else "full")
    return 0


if __name__ == "__main__":
    sys.exit(main())
