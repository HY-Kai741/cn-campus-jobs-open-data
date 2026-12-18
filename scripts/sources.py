"""Source registry for public campus-recruitment job APIs.

Only public, unauthenticated endpoints are listed here. Every source records
its endpoint, robots/terms status and redistribution note in SOURCES.md.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"

SOURCES = {
    "guopin": {
        "name": "国聘(iguopin.com)",
        "company": "国聘平台",
        "kind": "public_platform_api",
        "endpoint": "POST https://gp-api.iguopin.com/api/jobs/v1/recom-job",
        "robots": "Disallow: (no paths disallowed)",
        "terms_status": "robots_allowed_terms_unclear",
        "redistribution": "仅聚合统计；原始 JD、联系人与链接不公开",
        "note": "返回字段含 contact_user/user_id，采集时丢弃；按 is_graduates/nature_cn 过滤校招/实习。",
    },
    "tencent": {
        "name": "腾讯校园招聘(join.qq.com)",
        "company": "腾讯",
        "kind": "company_campus_api",
        "endpoint": "POST https://join.qq.com/api/v1/position/searchPosition; GET https://join.qq.com/api/v1/jobDetails/getJobDetailsByPostId",
        "robots": "robots.txt 返回 301 HTML，不是有效规则",
        "terms_status": "robots_allowed_terms_unclear",
        "redistribution": "仅聚合统计；原始 JD、联系人与链接不公开",
        "note": "校园招聘公开接口，无登录；列表分页 pageSize<=100，详情按 postId 查询。",
    },
    "netease": {
        "name": "网易校园招聘(hr.163.com)",
        "company": "网易",
        "kind": "company_campus_api",
        "endpoint": "POST https://hr.163.com/api/hr163/position/queryPage",
        "robots": "robots.txt 返回 HTML 页面，不是有效规则",
        "terms_status": "robots_allowed_terms_unclear",
        "redistribution": "仅聚合统计；原始 JD、联系人与链接不公开",
        "note": "workType=1 为校园/实习；列表响应已含 description/requirement，无需详情请求。",
    },
    "bytedance": {
        "name": "字节跳动校园招聘(jobs.bytedance.com)",
        "company": "字节跳动",
        "kind": "company_campus_api",
        "endpoint": "POST https://jobs.bytedance.com/api/v1/search/job/posts",
        "robots": "未核验",
        "terms_status": "robots_allowed_terms_unclear",
        "redistribution": "仅聚合统计；原始 JD、联系人与链接不公开",
        "note": "portal-channel: campus；recruitment_id_list 201=正式校招，202=实习。",
    },
}

EXCLUDED_SOURCES = {
    "liepin": "第三方招聘聚合平台（api-c.liepin.com），不作为官方公开接口纳入。",
    "24365": "国家大学生就业服务平台列表接口需要登录，不绕过。",
    "jobonline": "就业在线接口使用加密参数，不绕过。",
}


def source_catalog() -> list[dict]:
    return [
        {"key": key, **value, "included": True}
        for key, value in SOURCES.items()
    ]


def load_skill_dictionary() -> list[dict]:
    return json.loads((DATA_DIR / "skills.json").read_text(encoding="utf-8"))
