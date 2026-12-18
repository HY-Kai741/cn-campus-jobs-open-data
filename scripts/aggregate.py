#!/usr/bin/env python
"""Aggregate cleaned jobs into small public JSON statistics.

Only aggregate counts and shares are written. Raw descriptions, source URLs,
job IDs and evidence text never leave this script.

Output shape (data/aggregates/aggregate.json):
- meta: sample size, sources, generated_at, collected_at
- coverage: skill match coverage and inference counts
- overall: skill table + education/experience/recruitment distributions
- groups: pre-computed slices for source filter, education filter and
  source x education combinations, so the Gallery page can filter without
  shipping raw records.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sources import DATA_DIR, SOURCES, load_skill_dictionary

CLEAN_PATH = DATA_DIR / "clean" / "jobs_clean.json"
OUT_PATH = DATA_DIR / "aggregates" / "aggregate.json"
TZ = timezone(timedelta(hours=8))

REQUIREMENT_MARKERS = (
    "任职要求",
    "任职资格",
    "任职条件",
    "岗位要求",
    "职位要求",
    "招聘要求",
    "岗位条件",
    "职位资格",
    "我们希望",
    "你需要",
    "要求：",
    "要求:",
)
DUTY_MARKERS = (
    "岗位职责",
    "工作职责",
    "职位描述",
    "工作内容",
    "岗位描述",
    "职责描述",
    "你将",
    "岗位工作",
)


def now_iso() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def keyword_pattern(keyword: str) -> re.Pattern[str]:
    escaped = re.escape(keyword)
    if re.search(r"[A-Za-z0-9]", keyword):
        return re.compile(rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])", re.IGNORECASE)
    return re.compile(escaped)


def split_sections(description: str) -> tuple[str, str, bool]:
    """Return (duty_text, requirement_text, section_known)."""
    text = description or ""
    positions = []
    for marker in REQUIREMENT_MARKERS:
        idx = text.find(marker)
        if idx >= 0:
            positions.append(idx)
    if positions:
        cut = min(positions)
        return text[:cut], text[cut:], True
    for marker in DUTY_MARKERS:
        idx = text.find(marker)
        if idx >= 0:
            return text[idx:], "", False
    return text, "", False


def match_skills(description: str, dictionary: list[dict]) -> dict[str, dict]:
    duty, requirement, section_known = split_sections(description)
    result: dict[str, dict] = {}
    for skill in dictionary:
        hits_req = any(keyword_pattern(kw).search(requirement) for kw in skill["keywords"])
        hits_duty = any(keyword_pattern(kw).search(duty) for kw in skill["keywords"])
        if not hits_req and not hits_duty:
            continue
        result[skill["skill_id"]] = {
            "in_requirement": bool(hits_req),
            "in_duty": bool(hits_duty),
            "section_known": section_known,
        }
    return result


def _pct(count: int, total: int) -> float:
    return round(count / total * 100, 1) if total else 0.0


def _dist(counter: Counter, total: int) -> list[dict]:
    return [
        {"label": label, "count": count, "share": _pct(count, total)}
        for label, count in counter.most_common()
    ]


class Slice:
    """Accumulates counts for one filter slice."""

    def __init__(self) -> None:
        self.total = 0
        self.matched = 0
        self.source: Counter = Counter()
        self.education: Counter = Counter()
        self.experience: Counter = Counter()
        self.recruitment: Counter = Counter()
        self.skill_jobs: Counter = Counter()
        self.skill_req: Counter = Counter()
        self.skill_duty_only: Counter = Counter()
        self.skill_section_unknown: Counter = Counter()

    def add(self, job: dict, matches: dict[str, dict]) -> None:
        self.total += 1
        self.source[job.get("source_key") or "unknown"] += 1
        self.education[job.get("education_requirement") or "未明确"] += 1
        self.experience[job.get("experience_requirement") or "未明确"] += 1
        self.recruitment[job.get("recruitment_type") or "未明确"] += 1
        if matches:
            self.matched += 1
        for skill_id, hit in matches.items():
            self.skill_jobs[skill_id] += 1
            if hit["in_requirement"]:
                self.skill_req[skill_id] += 1
            elif not hit["section_known"]:
                self.skill_section_unknown[skill_id] += 1
            else:
                self.skill_duty_only[skill_id] += 1

    def to_dict(self, dictionary: list[dict]) -> dict:
        names = {s["skill_id"]: s["name"] for s in dictionary}
        skills = []
        for skill_id, count in self.skill_jobs.most_common():
            skills.append(
                {
                    "skill_id": skill_id,
                    "name": names.get(skill_id, skill_id),
                    "job_count": count,
                    "share_all": _pct(count, self.total),
                    "share_matched": _pct(count, self.matched),
                    "requirement_job_count": self.skill_req[skill_id],
                    "duty_only_job_count": self.skill_duty_only[skill_id],
                    "section_unknown_job_count": self.skill_section_unknown[skill_id],
                }
            )
        return {
            "sample_size": self.total,
            "matched_jobs": self.matched,
            "matched_share": _pct(self.matched, self.total),
            "skills": skills,
            "education_dist": _dist(self.education, self.total),
            "experience_dist": _dist(self.experience, self.total),
            "recruitment_type_dist": _dist(self.recruitment, self.total),
        }


def aggregate_jobs(jobs: list[dict], dictionary: list[dict], generated_at: str | None = None) -> dict:
    overall = Slice()
    by_source: dict[str, Slice] = defaultdict(Slice)
    by_education: dict[str, Slice] = defaultdict(Slice)
    by_cell: dict[str, Slice] = defaultdict(Slice)
    company_counter: Counter = Counter()
    location_counter: Counter = Counter()
    edu_inferred = 0
    exp_inferred = 0
    missing_location = 0

    for job in jobs:
        source = job.get("source_key") or "unknown"
        education = job.get("education_requirement") or "未明确"
        matches = match_skills(job.get("description") or "", dictionary)
        overall.add(job, matches)
        by_source[source].add(job, matches)
        by_education[education].add(job, matches)
        by_cell[f"{source}|{education}"].add(job, matches)
        company_counter[job.get("company_name") or "未填"] += 1
        if job.get("education_inferred"):
            edu_inferred += 1
        if job.get("experience_inferred"):
            exp_inferred += 1
        location = job.get("location") or ""
        if not location:
            missing_location += 1
        else:
            cities = [c.strip() for c in location.split("/") if c.strip()]
            for city in dict.fromkeys(cities):
                location_counter[city] += 1

    total = overall.total
    names = {s["skill_id"]: s["name"] for s in dictionary}
    source_dist = [
        {
            "source_key": key,
            "name": SOURCES.get(key, {}).get("name", key),
            "company": SOURCES.get(key, {}).get("company", key),
            "count": count,
            "share": _pct(count, total),
        }
        for key, count in overall.source.most_common()
    ]

    # Only keep cells that exist, plus source-only and education-only slices.
    groups = {
        "overall": overall.to_dict(dictionary),
        "by_source": {key: sl.to_dict(dictionary) for key, sl in by_source.items()},
        "by_education": {key: sl.to_dict(dictionary) for key, sl in by_education.items()},
        "by_cell": {key: sl.to_dict(dictionary) for key, sl in by_cell.items()},
    }

    return {
        "meta": {
            "generated_at": generated_at or now_iso(),
            "sample_size": total,
            "source_count": len(by_source),
            "company_count": len(company_counter),
            "skill_dictionary_size": len(dictionary),
            "collected_at": max((j.get("collected_at") or "" for j in jobs), default=""),
            "scope": "公开校招/实习接口快照；仅聚合统计，不含原始 JD 与联系方式",
        },
        "skills": [{"skill_id": s["skill_id"], "name": s["name"]} for s in dictionary],
        "coverage": {
            "skill_matched_jobs": overall.matched,
            "skill_matched_share": _pct(overall.matched, total),
            "skill_unmatched_jobs": total - overall.matched,
            "education_inferred_jobs": edu_inferred,
            "experience_inferred_jobs": exp_inferred,
            "missing_location_jobs": missing_location,
        },
        "skill_top": groups["overall"]["skills"],
        "groups": groups,
        "source_dist": source_dist,
        "education_dist": groups["overall"]["education_dist"],
        "experience_dist": groups["overall"]["experience_dist"],
        "recruitment_type_dist": groups["overall"]["recruitment_type_dist"],
        "company_top": _dist(company_counter, total)[:20],
        "location_top": _dist(location_counter, total)[:20],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Aggregate cleaned jobs")
    parser.add_argument("--clean", default=str(CLEAN_PATH))
    parser.add_argument("--out", default=str(OUT_PATH))
    args = parser.parse_args()

    payload = json.loads(Path(args.clean).read_text(encoding="utf-8"))
    jobs = payload.get("jobs") if isinstance(payload, dict) else payload
    dictionary = load_skill_dictionary()
    result = aggregate_jobs(jobs, dictionary, generated_at=payload.get("cleaned_at") if isinstance(payload, dict) else None)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "sample_size": result["meta"]["sample_size"],
                "source_count": result["meta"]["source_count"],
                "company_count": result["meta"]["company_count"],
                "top_skills": result["skill_top"][:5],
                "coverage": result["coverage"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
