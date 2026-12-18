# 数据来源与核验状态

采集日期：2026-12-17。所有来源均为公开、免登录接口，采集时已限速。

| 来源 | 类型 | 接口 | robots.txt 核验 | 条款状态 | 公开范围 |
|---|---|---|---|---|---|
| 国聘(iguopin.com) | 招聘平台公开接口 | `POST https://gp-api.iguopin.com/api/jobs/v1/recom-job` | `Disallow:`（未禁止路径） | 条款未明确 | 仅聚合统计 |
| 腾讯校园招聘(join.qq.com) | 企业校招公开接口 | `POST https://join.qq.com/api/v1/position/searchPosition`；`GET https://join.qq.com/api/v1/jobDetails/getJobDetailsByPostId` | robots.txt 返回 301 HTML，不是有效规则 | 条款未明确 | 仅聚合统计 |
| 网易校园招聘(hr.163.com) | 企业校招公开接口 | `POST https://hr.163.com/api/hr163/position/queryPage` | robots.txt 返回 HTML 页面，不是有效规则 | 条款未明确 | 仅聚合统计 |
| 字节跳动校园招聘(jobs.bytedance.com) | 企业校招公开接口 | `POST https://jobs.bytedance.com/api/v1/search/job/posts` | 未核验 | 条款未明确 | 仅聚合统计 |

## 未纳入的来源

- **猎聘 `api-c.liepin.com`**：第三方招聘聚合平台，不作为官方公开接口纳入。
- **国家大学生就业服务平台（24365）**：列表接口需要登录，不绕过。
- **就业在线**：接口使用加密请求参数，不绕过。

## 采集字段与丢弃字段

采集阶段只保留分析所需字段：

```text
job_id, title, company_name, location,
education_requirement, experience_requirement,
recruitment_type, description, source_key, source_name,
source_url, collected_at
```

以下字段在采集时直接丢弃，不写入本地原始文件：

- 国聘接口中的 `contact_user`、`user_id`、`notes`、`apply_instruction` 等可能含联系方式的字段
- 任何账号、Token、Cookie、验证码、登录态

## 隐私处理

- 清洗阶段对 `description` 扫描邮箱、手机号、座机号、身份证号模式；命中则整条剔除。
- 公开的 `data/aggregates/aggregate.json` 不包含 `description`、`source_url`、`job_id`、`evidence` 等原始字段。
- `check.py` 会再次扫描聚合结果，确保无上述字段和联系方式模式。

## 下架与联系

如果来源平台认为本仓库的聚合统计不合适，请通过仓库 Issue 联系维护者，我们会删除相关聚合结果或来源条目。
