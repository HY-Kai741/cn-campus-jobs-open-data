#!/usr/bin/env python
"""Clean collected jobs and write data/clean/jobs_clean.json (gitignored).

Rules:
- normalize HTML / whitespace / zero-width chars
- drop descriptions shorter than 40 chars
- drop records containing email / phone / ID-card patterns
- drop duplicate company+title+description
- normalize city names and education / experience labels
"""

from __future__ import annotations

import argparse
import html
import json
import re
from collections import Counter
from pathlib import Path

from sources import DATA_DIR

ROOT = DATA_DIR.parent
RAW_PATH = DATA_DIR / "raw" / "jobs.json"
CLEAN_PATH = DATA_DIR / "clean" / "jobs_clean.json"

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?86[-\s]?)?1[3-9]\d{9}(?!\d)")
LANDLINE_RE = re.compile(r"(?<!\d)0\d{2,3}[- ]\d{7,8}(?!\d)")
ID_RE = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")
TAG_RE = re.compile(r"<[^>]+>")
CTRL_RE = re.compile(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u200b-\u200f\u202a-\u202e\ufeff]")
MULTI_WS_RE = re.compile(r"[ \t\u3000]{2,}")
MULTI_NL_RE = re.compile(r"\n{3,}")
FAKE_MARKERS = ("【模拟岗位】", "本条为项目内置模拟招聘信息", "模拟招聘信息")

EDU_MAP = {
    "大学本科": "本科",
    "大学专科": "大专",
    "专科": "大专",
    "本科": "本科",
    "硕士": "硕士",
    "硕士研究生": "硕士",
    "博士": "博士",
    "博士研究生": "博士",
    "无学历要求": "不限",
    "不限": "不限",
    "学历不限": "不限",
}
EXP_MAP = {
    "应届": "应届",
    "应届生": "应届",
    "应届毕业生": "应届",
    "在校生": "在校生",
    "实习生": "实习",
    "实习": "实习",
    "不限": "不限",
    "经验不限": "不限",
    "无经验要求": "不限",
}


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = html.unescape(str(text))
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = TAG_RE.sub("\n", text)
    text = CTRL_RE.sub("", text)
    text = MULTI_WS_RE.sub(" ", text)
    text = MULTI_NL_RE.sub("\n\n", text)
    return "\n".join(line.strip() for line in text.split("\n")).strip()


def normalize_city(value: str) -> str:
    text = clean_text(value)
    if not text:
        return ""
    parts = [p.strip() for p in re.split(r"[/、,，]", text) if p.strip()]
    out: list[str] = []
    for part in parts:
        part = part.replace("市", "").strip()
        part = re.split(r"[-—]", part)[0].strip()
        if part and part not in out:
            out.append(part)
    return " / ".join(out)[:80]


def normalize_education(value: str) -> str:
    """Use the source-declared field only; never infer a minimum threshold from JD text."""
    raw = clean_text(value)
    if raw in EDU_MAP and raw not in {"", "未明确"}:
        return EDU_MAP[raw]
    return "未明确"


def normalize_experience(value: str) -> str:
    """Use the source-declared field only; never backfill from recruitment type."""
    raw = clean_text(value)
    if raw in EXP_MAP:
        return EXP_MAP[raw]
    return "未明确"


def normalize_recruitment_type(value: str, source_key: str = "") -> str:
    text = clean_text(value)
    # NetEase workType=1 covers campus + intern together; the API does not split them.
    if source_key == "netease":
        return "校招/实习（未区分）"
    if "实习" in text:
        return "实习"
    if any(k in text for k in ("校招", "校园", "应届", "正式")):
        return "校招"
    if "社招" in text or "社会招聘" in text:
        return "社招"
    return "未明确"


def has_privacy_issue(text: str) -> bool:
    return bool(
        EMAIL_RE.search(text)
        or PHONE_RE.search(text)
        or LANDLINE_RE.search(text)
        or ID_RE.search(text)
    )


def clean_job(job: dict) -> tuple[dict | None, str]:
    title = clean_text(job.get("title") or "")[:120]
    company = clean_text(job.get("company_name") or "")[:120]
    description = clean_text(job.get("description") or "")
    if not title:
        return None, "empty_title"
    if len(description) < 40:
        return None, "short_description"
    if any(marker in description for marker in FAKE_MARKERS):
        return None, "fake_marker"
    if has_privacy_issue(description):
        return None, "privacy"
    source_key = str(job.get("source_key") or "")
    recruitment_type = normalize_recruitment_type(job.get("recruitment_type") or "", source_key)
    if recruitment_type == "社招":
        return None, "social_hire"
    edu = normalize_education(job.get("education_requirement") or "")
    exp = normalize_experience(job.get("experience_requirement") or "")
    cleaned = {
        "job_id": str(job.get("job_id") or ""),
        "title": title,
        "company_name": company,
        "location": normalize_city(job.get("location") or ""),
        "education_requirement": edu,
        "experience_requirement": exp,
        "recruitment_type": recruitment_type,
        "description": description[:20000],
        "source_key": str(job.get("source_key") or ""),
        "source_name": str(job.get("source_name") or ""),
        "source_url": str(job.get("source_url") or ""),
        "collected_at": str(job.get("collected_at") or ""),
    }
    return cleaned, ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean collected jobs")
    parser.add_argument("--raw", default=str(RAW_PATH))
    parser.add_argument("--out", default=str(CLEAN_PATH))
    args = parser.parse_args()

    payload = json.loads(Path(args.raw).read_text(encoding="utf-8"))
    jobs = payload.get("jobs") if isinstance(payload, dict) else payload
    stats = Counter()
    kept: list[dict] = []
    seen: set[tuple[str, str, str]] = set()
    for job in jobs:
        cleaned, reason = clean_job(job)
        if cleaned is None:
            stats[reason] += 1
            continue
        signature = (cleaned["company_name"], cleaned["title"], cleaned["description"])
        if signature in seen:
            stats["duplicate"] += 1
            continue
        seen.add(signature)
        kept.append(cleaned)
        stats["kept"] += 1

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    result = {
        "cleaned_at": payload.get("collected_at", "") if isinstance(payload, dict) else "",
        "input": len(jobs),
        "kept": len(kept),
        "stats": dict(stats),
        "jobs": kept,
    }
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"input": len(jobs), "kept": len(kept), "stats": dict(stats)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
