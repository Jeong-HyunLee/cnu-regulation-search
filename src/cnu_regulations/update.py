"""
Periodic update: collect every source, set older editions aside, rebuild the index and report what changed.

Usage: cnu-update [--oc API_KEY]
Exit code 1 means a source failed or returned far fewer texts than last time.
Without an API key only the 산학협력단 rules are collected.
"""

import argparse
import hashlib
import json
import os
import re
from pathlib import Path

from . import build_index, collect_iuc, collect_law, collect_univ
from .config import get_data_dir

SHRINK_LIMIT = 0.9  # a source that returns less than this share of its last count is reported


def survey(text_dir):
    """File name -> hash of the body without whitespace (a changed line layout alone is not a change)."""
    result = {}
    for path in text_dir.glob("*.txt"):
        body = build_index.get_body(path.read_text(encoding="utf-8", errors="replace"))
        result[path.name] = hashlib.sha256(re.sub(r"\s+", "", body).encode("utf-8")).hexdigest()
    return result


def set_aside_old_editions(data_dir):
    """Keep the newest edition of each university rule and law in texts/; move older ones to texts-superseded/."""
    old_dir = data_dir / "texts-superseded"
    groups = {}
    for path in sorted((data_dir / "texts").glob("*.txt")):
        if not path.name.startswith(("univ_", "law_")):
            continue
        meta = build_index.parse_metadata(path.read_text(encoding="utf-8", errors="replace"))
        name, number = meta.get("NAME"), meta.get("LAW_GO_KR_ID", "")
        if not name or not number.isdigit():
            continue
        key = (path.name.split("_")[0], re.sub(r"[\s_\-·ㆍ]", "", name))
        groups.setdefault(key, []).append((meta.get("PROMULGATION_DATE", ""), int(number), path))
    moved = []
    for editions in groups.values():
        for _, _, path in sorted(editions)[:-1]:
            old_dir.mkdir(exist_ok=True)
            path.replace(old_dir / path.name)
            moved.append(path.name)
    return moved


def run(oc=None, data_dir=None):
    """Run one update and return a report dict."""
    oc = oc or os.environ.get("LAW_GO_KR_OC")
    data_dir = Path(data_dir) if data_dir is not None else get_data_dir()
    text_dir = data_dir / "texts"
    text_dir.mkdir(parents=True, exist_ok=True)
    state_path = data_dir / "update-state.json"
    counts = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    before = survey(text_dir)

    collectors = [("iuc", lambda: collect_iuc.run(data_dir=data_dir))]
    if oc:
        collectors += [
            ("univ", lambda: collect_univ.run(oc=oc, data_dir=data_dir)),
            ("law", lambda: collect_law.run(oc=oc, data_dir=data_dir)),
        ]
    problems = []
    for source, collect in collectors:
        try:
            count = collect()
        except Exception as e:
            # the message of a request error carries the URL with the API key: print the type only
            problems.append(f"{source}: failed ({type(e).__name__})")
            continue
        if not count:
            problems.append(f"{source}: collected nothing")
        elif count < SHRINK_LIMIT * counts.get(source, 0):
            problems.append(f"{source}: {count} texts, {counts[source]} last time")
        else:
            counts[source] = count

    set_aside_old_editions(data_dir)
    after = survey(text_dir)
    build_index.run(data_dir=data_dir)
    state_path.write_text(json.dumps(counts, indent=1), encoding="utf-8")
    return {
        "added": sorted(set(after) - set(before)),
        "changed": sorted(name for name in after if name in before and after[name] != before[name]),
        "removed": sorted(set(before) - set(after)),
        "problems": problems,
        "skipped": [] if oc else ["univ", "law"],
    }


def main():
    parser = argparse.ArgumentParser(description="Update the CNU regulation collection and report changes")
    parser.add_argument("--oc", help="law.go.kr API key. Also reads LAW_GO_KR_OC env var.")
    args = parser.parse_args()
    report = run(oc=args.oc)
    print("\n=== Update report ===")
    for key in ("problems", "added", "changed", "removed"):
        print(f"{key}: {len(report[key])}")
        for item in report[key]:
            print(f"  - {item}")
    if report["skipped"]:
        print("skipped (no API key): " + ", ".join(report["skipped"]))
    return 1 if report["problems"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
