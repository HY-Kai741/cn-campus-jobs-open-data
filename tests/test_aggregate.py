from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from aggregate import aggregate_jobs, match_skills, split_sections  # noqa: E402
from clean import clean_job, clean_text, has_privacy_issue, normalize_city  # noqa: E402

DICT = [
    {"skill_id": "python", "name": "Python", "keywords": ["Python"]},
    {"skill_id": "sql", "name": "SQL", "keywords": ["SQL"]},
    {"skill_id": "communication", "name": "沟通协作", "keywords": ["沟通"]},
]


def make_job(**overrides):
    job = {
        "job_id": "job-test-1",
        "title": "数据分析实习生",
        "company_name": "测试公司",
        "location": "北京市",
        "education_requirement": "本科",
        "experience_requirement": "实习",
        "recruitment_type": "实习",
        "description": "岗位职责：负责数据清洗。任职要求：熟悉 Python 和 SQL，具备沟通能力。",
        "source_key": "guopin",
        "source_name": "国聘(iguopin.com)",
        "source_url": "https://example.com/job/1",
        "collected_at": "2026-12-17T10:00:00+08:00",
    }
    job.update(overrides)
    return job


class CleanTests(unittest.TestCase):
    def test_clean_text_strips_html_and_whitespace(self):
        self.assertEqual(clean_text("<p>岗位职责</p>\n\n\n<br/>任职要求"), "岗位职责\n\n任职要求")

    def test_normalize_city(self):
        self.assertEqual(normalize_city("北京市 / 上海市"), "北京 / 上海")
        self.assertEqual(normalize_city("杭州-滨江区"), "杭州")
        self.assertEqual(normalize_city(""), "")

    def test_privacy_detection(self):
        self.assertTrue(has_privacy_issue("简历发送到 hr@example.com"))
        self.assertTrue(has_privacy_issue("联系电话 13812345678"))
        self.assertFalse(has_privacy_issue("负责数据分析和沟通"))

    def test_clean_job_rejects_short_and_privacy(self):
        short, reason = clean_job(make_job(description="太短"))
        self.assertIsNone(short)
        self.assertEqual(reason, "short_description")
        leaked, reason = clean_job(make_job(description="岗位职责：" + "负责数据" * 10 + " 邮箱 hr@example.com"))
        self.assertIsNone(leaked)
        self.assertEqual(reason, "privacy")

    def test_clean_job_does_not_infer_education_or_experience(self):
        cleaned, _ = clean_job(
            make_job(
                education_requirement="未明确",
                experience_requirement="未明确",
                description="岗位职责：负责数据清洗、数据整理与报表输出。任职要求：本科及以上学历，熟悉 Python，具备良好沟通能力。",
            )
        )
        self.assertEqual(cleaned["education_requirement"], "未明确")
        self.assertEqual(cleaned["experience_requirement"], "未明确")
        self.assertNotIn("education_inferred", cleaned)
        self.assertNotIn("experience_inferred", cleaned)

    def test_clean_job_rejects_social_hire(self):
        cleaned, reason = clean_job(make_job(recruitment_type="社招"))
        self.assertIsNone(cleaned)
        self.assertEqual(reason, "social_hire")

    def test_netease_recruitment_type_is_not_split(self):
        cleaned, _ = clean_job(make_job(source_key="netease", recruitment_type="校招/实习"))
        self.assertEqual(cleaned["recruitment_type"], "校招/实习（未区分）")


class AggregateTests(unittest.TestCase):
    def test_split_sections(self):
        duty, req, known = split_sections("岗位职责：负责数据清洗。任职要求：熟悉 Python")
        self.assertTrue(known)
        self.assertIn("岗位职责", duty)
        self.assertIn("Python", req)

    def test_match_skills_requirement_vs_duty(self):
        hits = match_skills("岗位职责：使用 SQL。任职要求：熟悉 Python，具备沟通能力。", DICT)
        self.assertTrue(hits["python"]["in_requirement"])
        self.assertFalse(hits["sql"]["in_requirement"])
        self.assertTrue(hits["sql"]["in_duty"])

    def test_aggregate_counts_and_shares(self):
        jobs = [clean_job(make_job())[0], clean_job(make_job(job_id="job-test-2", company_name="另一家公司"))[0]]
        result = aggregate_jobs(jobs, DICT, generated_at="2026-12-17T10:00:00+08:00")
        self.assertEqual(result["meta"]["sample_size"], 2)
        self.assertEqual(result["meta"]["source_count"], 1)
        self.assertEqual(result["coverage"]["skill_matched_jobs"], 2)
        python = next(item for item in result["skill_top"] if item["skill_id"] == "python")
        self.assertEqual(python["job_count"], 2)
        self.assertEqual(python["share_all"], 100.0)
        self.assertEqual(python["requirement_job_count"], 2)
        edu_sum = sum(item["count"] for item in result["education_dist"])
        self.assertEqual(edu_sum, 2)
        self.assertIn("by_recruitment", result["groups"])
        self.assertIn("实习", result["groups"]["by_recruitment"])
        self.assertIn("guopin|实习", result["groups"]["by_cell"])


if __name__ == "__main__":
    unittest.main()
