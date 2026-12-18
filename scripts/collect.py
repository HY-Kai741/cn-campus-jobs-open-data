#!/usr/bin/env python
"""Collect public campus-recruitment postings from official/public APIs.

Writes raw records to data/raw/jobs.json (gitignored). Only public,
unauthenticated endpoints are used; requests are rate-limited.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sources import DATA_DIR, SOURCES

ROOT = DATA_DIR.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import urllib.error  # noqa: E402
import urllib.request  # noqa: E402

TZ = timezone(timedelta(hours=8))
RAW_DIR = DATA_DIR / "raw"
RAW_PATH = RAW_DIR / "jobs.json"

GUOPIN_API = "https://gp-api.iguopin.com/api/jobs/v1/recom-job"
TENCENT_API = "https://join.qq.com/api/v1/position/searchPosition"
TENCENT_DETAIL = "https://join.qq.com/api/v1/jobDetails/getJobDetailsByPostId"
NETEASE_API = "https://hr.163.com/api/hr163/position/queryPage"
BYTEDANCE_API = "https://jobs.bytedance.com/api/v1/search/job/posts"


def now_iso() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _post_json(url: str, body: dict, headers: dict, retries: int = 3) -> dict:
    data = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    last: Exception | None = None
    for attempt in range(retries):
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=40) as response:
                raw = response.read()
            return json.loads(raw.decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last = exc
            if attempt < retries - 1:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"POST {url} failed: {last}")


def _get_json(url: str, headers: dict, retries: int = 3) -> dict:
    last: Exception | None = None
    for attempt in range(retries):
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=40) as response:
                raw = response.read()
            return json.loads(raw.decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last = exc
            if attempt < retries - 1:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"GET {url} failed: {last}")


def collect_guopin(delay: float) -> list[dict]:
    headers = {
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": "https://www.iguopin.com",
        "Referer": "https://www.iguopin.com/job",
        "User-Agent": "Mozilla/5.0",
    }
    rows: dict[str, dict] = {}
    collected_at = now_iso()
    for page in range(1, 21):
        payload = _post_json(
            GUOPIN_API,
            {
                "search": {"page": page, "page_size": 20},
                "recom": {"update_time": True, "company_nature": True, "hot_job": True},
            },
            headers,
        )
        data = payload.get("data") or {}
        items = data.get("list") or []
        if not items:
            break
        for row in items:
            nature = str(row.get("nature_cn") or "")
            if nature == "社招" or nature == "社会招聘":
                continue
            if not (row.get("is_graduates") or nature in {"校招", "实习", "校园招聘"}):
                continue
            job_id = str(row.get("job_id") or "")
            if not job_id:
                continue
            rows[job_id] = {
                "job_id": f"job-gp-{job_id}",
                "title": str(row.get("job_name") or "")[:120],
                "company_name": str(row.get("company_name") or "")[:120],
                "location": " / ".join(
                    str(x.get("name") or "") for x in (row.get("district_list") or []) if isinstance(x, dict)
                )[:80],
                "education_requirement": str(row.get("education_cn") or "未明确").strip()[:80],
                "experience_requirement": str(row.get("experience_cn") or "未明确").strip()[:80],
                "recruitment_type": str(row.get("nature_cn") or "校招")[:20],
                "description": str(row.get("contents") or "")[:20000],
                "source_name": SOURCES["guopin"]["name"],
                "source_key": "guopin",
                "source_url": f"https://www.iguopin.com/job/detail?id={job_id}",
                "collected_at": collected_at,
            }
        time.sleep(delay)
        if len(items) < 20:
            break
    return list(rows.values())


def collect_tencent(delay: float) -> list[dict]:
    headers = {
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": "https://join.qq.com",
        "Referer": "https://join.qq.com/post.html",
        "User-Agent": "Mozilla/5.0",
        "Accept": "application/json, text/plain, */*",
    }
    collected_at = now_iso()
    positions: dict[str, dict] = {}
    for page_index in range(1, 21):
        payload = _post_json(
            TENCENT_API,
            {
                "projectIdList": [],
                "projectMappingIdList": [],
                "keyword": "",
                "bgList": [],
                "workCountryType": 0,
                "workCityList": [],
                "recruitCityList": [],
                "positionFidList": [],
                "pageIndex": page_index,
                "pageSize": 100,
            },
            headers,
        )
        data = payload.get("data") or {}
        items = data.get("positionList") or []
        if not items:
            break
        for row in items:
            post_id = str(row.get("postId") or "")
            if not post_id:
                continue
            positions[post_id] = row
        time.sleep(delay)
        if len(items) < 100:
            break

    records: list[dict] = []
    for post_id, row in positions.items():
        detail = _get_json(
            f"{TENCENT_DETAIL}?postId={post_id}&timestamp={int(time.time() * 1000)}",
            {
                "Origin": "https://join.qq.com",
                "Referer": f"https://join.qq.com/post_detail.html?postid={post_id}",
                "User-Agent": "Mozilla/5.0",
                "Accept": "application/json, text/plain, */*",
            },
        )
        d = detail.get("data") or {}
        desc = str(d.get("desc") or d.get("topicDetail") or d.get("introduction") or "")
        req = str(d.get("request") or d.get("topicRequirement") or "")
        description = "\n\n".join(x for x in (desc, req) if x)
        if not description:
            continue
        cities = d.get("workCityList") or []
        if isinstance(cities, list):
            location = " / ".join(str(x) for x in cities if x)[:80]
        else:
            location = str(cities or d.get("workCity") or "")[:80]
        records.append(
            {
                "job_id": f"job-tc-{post_id}",
                "title": str(d.get("title") or row.get("positionTitle") or "")[:120],
                "company_name": SOURCES["tencent"]["company"],
                "location": location,
                "education_requirement": "未明确",
                "experience_requirement": "未明确",
                "recruitment_type": str(d.get("recruitLabelName") or row.get("recruitLabelName") or "校招")[:20],
                "description": description[:20000],
                "source_name": SOURCES["tencent"]["name"],
                "source_key": "tencent",
                "source_url": f"https://join.qq.com/post_detail.html?postid={post_id}",
                "collected_at": collected_at,
            }
        )
        time.sleep(delay)
    return records


def collect_netease(delay: float) -> list[dict]:
    headers = {
        "Content-Type": "application/json",
        "Referer": "https://hr.163.com/",
        "User-Agent": "Mozilla/5.0",
    }
    collected_at = now_iso()
    rows: dict[str, dict] = {}
    for page in range(1, 20):
        payload = _post_json(
            NETEASE_API,
            {"currentPage": page, "pageSize": 100, "workType": "1"},
            headers,
        )
        data = payload.get("data") or {}
        items = data.get("list") or []
        if not items:
            break
        for row in items:
            post_id = str(row.get("id") or "")
            if not post_id:
                continue
            desc = str(row.get("description") or "")
            req = str(row.get("requirement") or "")
            description = "\n\n".join(x for x in (desc, req) if x)
            if not description:
                continue
            places = row.get("workPlaceNameList") or []
            rows[post_id] = {
                "job_id": f"job-ne-{post_id}",
                "title": str(row.get("name") or "")[:120],
                "company_name": SOURCES["netease"]["company"],
                "location": " / ".join(str(x) for x in places if x)[:80],
                "education_requirement": str(row.get("reqEducationName") or "未明确").strip()[:80],
                "experience_requirement": str(row.get("reqWorkYearsName") or "未明确").strip()[:80],
                "recruitment_type": "校招/实习",
                "description": description[:20000],
                "source_name": SOURCES["netease"]["name"],
                "source_key": "netease",
                "source_url": f"https://hr.163.com/job-detail.html?id={post_id}",
                "collected_at": collected_at,
            }
        time.sleep(delay)
        if len(items) < 100 or data.get("lastPage"):
            break
    return list(rows.values())


def collect_bytedance(delay: float) -> list[dict]:
    headers = {
        "Content-Type": "application/json",
        "portal-channel": "campus",
        "portal-platform": "pc",
        "website-path": "campus",
        "Origin": "https://jobs.bytedance.com",
        "Referer": "https://jobs.bytedance.com/campus/position",
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
    }
    collected_at = now_iso()
    rows: dict[str, dict] = {}
    for recruitment_id, label in (("201", "正式"), ("202", "实习")):
        for offset in range(0, 6000, 100):
            payload = _post_json(
                BYTEDANCE_API,
                {
                    "keyword": "",
                    "limit": 100,
                    "offset": offset,
                    "portal_type": 3,
                    "portal_entrance": 1,
                    "language": "zh",
                    "recruitment_id_list": [recruitment_id],
                },
                headers,
            )
            data = payload.get("data") or {}
            items = data.get("job_post_list") or []
            if not items:
                break
            for row in items:
                post_id = str(row.get("id") or "")
                if not post_id:
                    continue
                desc = str(row.get("description") or "")
                req = str(row.get("requirement") or "")
                description = "\n\n".join(x for x in (desc, req) if x)
                if not description:
                    continue
                city_info = row.get("city_info") or {}
                city_list = row.get("city_list") or []
                cities = [city_info.get("name")] if city_info.get("name") else []
                for city in city_list:
                    if isinstance(city, dict) and city.get("name") and city.get("name") not in cities:
                        cities.append(city.get("name"))
                rows[post_id] = {
                    "job_id": f"job-bd-{post_id}",
                    "title": str(row.get("title") or "")[:120],
                    "company_name": SOURCES["bytedance"]["company"],
                    "location": " / ".join(cities)[:80],
                    "education_requirement": "未明确",
                    "experience_requirement": "未明确",
                    "recruitment_type": label,
                    "description": description[:20000],
                    "source_name": SOURCES["bytedance"]["name"],
                    "source_key": "bytedance",
                    "source_url": f"https://jobs.bytedance.com/campus/position/{post_id}/detail",
                    "collected_at": collected_at,
                }
            time.sleep(delay)
            if len(items) < 100:
                break
    return list(rows.values())


COLLECTORS = {
    "guopin": collect_guopin,
    "tencent": collect_tencent,
    "netease": collect_netease,
    "bytedance": collect_bytedance,
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect public campus-recruitment jobs")
    parser.add_argument("--sources", default="guopin,tencent,netease,bytedance")
    parser.add_argument("--delay", type=float, default=0.2, help="seconds between requests")
    parser.add_argument("--out", default=str(RAW_PATH))
    parser.add_argument("--per-source-limit", type=int, default=0)
    args = parser.parse_args()

    selected = [s.strip() for s in args.sources.split(",") if s.strip()]
    all_rows: list[dict] = []
    summary: dict[str, dict] = {}
    for key in selected:
        if key not in COLLECTORS:
            raise SystemExit(f"unknown source: {key}")
        started = time.time()
        rows = COLLECTORS[key](args.delay)
        if args.per_source_limit:
            rows = rows[: args.per_source_limit]
        all_rows.extend(rows)
        summary[key] = {
            "collected": len(rows),
            "elapsed_seconds": round(time.time() - started, 1),
            "status": "ok",
        }
        print(f"{key}: {len(rows)} rows ({summary[key]['elapsed_seconds']}s)", flush=True)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "collected_at": now_iso(),
        "sources": selected,
        "summary": summary,
        "jobs": all_rows,
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {out} ({len(all_rows)} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
