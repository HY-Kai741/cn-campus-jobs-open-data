#!/usr/bin/env python
"""Validate the public aggregate output.

Checks:
- no private fields / raw text / URLs / contact patterns in aggregates
- counts add up and shares are within 0..100
- sample size matches the clean snapshot when available
- aggregate is reproducible from the clean snapshot
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from aggregate import aggregate_jobs
from sources import DATA_DIR, load_skill_dictionary

AGG_PATH = DATA_DIR / "aggregates" / "aggregate.json"
CLEAN_PATH = DATA_DIR / "clean" / "jobs_clean.json"

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
FORBIDDEN_KEYS = {"description", "source_url", "evidence", "job_id", "contact_user", "user_id"}


def walk_keys(obj, path: str = "") -> list[str]:
    hits: list[str] = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key in FORBIDDEN_KEYS:
                hits.append(f"{path}.{key}")
            hits.extend(walk_keys(value, f"{path}.{key}"))
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            hits.extend(walk_keys(value, f"{path}[{index}]"))
    return hits


def main() -> int:
    parser = argparse.ArgumentParser(description="Check aggregate output")
    parser.add_argument("--aggregate", default=str(AGG_PATH))
    parser.add_argument("--clean", default=str(CLEAN_PATH))
    parser.add_argument("--reproducible", action="store_true")
    args = parser.parse_args()

    aggregate = json.loads(Path(args.aggregate).read_text(encoding="utf-8"))
    errors: list[str] = []

    forbidden = walk_keys(aggregate)
    if forbidden:
        errors.append(f"forbidden keys: {forbidden[:5]}")

    raw = json.dumps(aggregate, ensure_ascii=False)
    if EMAIL_RE.search(raw):
        errors.append("email pattern found in aggregate")
    if PHONE_RE.search(raw):
        errors.append("phone pattern found in aggregate")

    meta = aggregate.get("meta") or {}
    total = int(meta.get("sample_size") or 0)
    if total <= 0:
        errors.append("sample_size is 0")

    for key in ("education_dist", "experience_dist", "recruitment_type_dist", "source_dist"):
        dist = aggregate.get(key) or []
        count_sum = sum(int(item.get("count") or 0) for item in dist)
        if count_sum != total:
            errors.append(f"{key} count sum {count_sum} != sample_size {total}")
        for item in dist:
            share = item.get("share")
            if share is not None and not (0 <= float(share) <= 100):
                errors.append(f"{key} share out of range: {item}")

    for item in aggregate.get("skill_top") or []:
        for field in ("share_all", "share_matched"):
            share = item.get(field)
            if share is not None and not (0 <= float(share) <= 100):
                errors.append(f"skill {item.get('skill_id')} {field} out of range")

    coverage = aggregate.get("coverage") or {}
    matched = int(coverage.get("skill_matched_jobs") or 0)
    if matched + int(coverage.get("skill_unmatched_jobs") or 0) != total:
        errors.append("coverage matched + unmatched != sample_size")

    clean_path = Path(args.clean)
    if clean_path.is_file():
        clean = json.loads(clean_path.read_text(encoding="utf-8"))
        jobs = clean.get("jobs") or []
        if len(jobs) != total:
            errors.append(f"clean snapshot has {len(jobs)} jobs, aggregate sample_size is {total}")
        if args.reproducible:
            regenerated = aggregate_jobs(jobs, load_skill_dictionary(), generated_at=meta.get("generated_at"))
            if regenerated != aggregate:
                errors.append("aggregate is not reproducible from clean snapshot")
    elif args.reproducible:
        errors.append(f"clean snapshot not found: {clean_path}")

    if errors:
        print("FAILED")
        for error in errors:
            print(f"- {error}")
        return 1
    print(
        json.dumps(
            {
                "status": "ok",
                "sample_size": total,
                "sources": len(aggregate.get("source_dist") or []),
                "skills": len(aggregate.get("skill_top") or []),
                "forbidden_keys": 0,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
