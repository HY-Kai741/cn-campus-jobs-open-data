# 中国校招岗位公开招聘接口聚合数据

这是一个面向数据分析与可视化练习的轻量数据集仓库：通过企业/招聘平台的**公开、免登录接口**采集校招与实习岗位，经过清洗后只发布**聚合统计**。

- 采集日期：2026-12-17
- 数据来源：国聘、腾讯校园招聘、网易校园招聘、字节跳动校园招聘的公开接口
- 公开范围：仅聚合统计（技能频次、学历/经验分布、渠道/城市/公司分布）
- 不公开：原始 JD 全文、投递链接、联系方式、个人数据

## 为什么只发布聚合统计

这些接口本身是公开可访问的，但来源平台**没有明确授予转载或再分发许可**。因此本仓库：

1. 不发布原始岗位描述和投递链接；
2. 不发布任何联系方式或个人信息；
3. 只发布用于统计分析的聚合结果；
4. 在 `SOURCES.md` 中如实记录每个来源的接口、robots 状态和条款状态。

如需使用原始数据，请直接访问对应招聘网站，或联系来源平台确认授权。

## 目录

```text
scripts/
  sources.py      # 来源清单与技能词典加载
  collect.py      # 公开接口采集（写入 data/raw/，已被 gitignore）
  clean.py        # HTML 清洗、去重、隐私过滤、字段归一化
  aggregate.py    # 生成聚合统计
  check.py        # 校验聚合结果与可复现性
data/
  skills.json     # 公开的技能关键词表
  sources.json    # 来源元数据（由 sources.py 导出）
  aggregates/
    aggregate.json  # 唯一公开的统计数据
tests/
  test_aggregate.py
```

## 快速开始

```bash
# 1. 采集（需要网络，限速）
python scripts/collect.py --sources guopin,tencent,netease,bytedance

# 2. 清洗
python scripts/clean.py

# 3. 聚合
python scripts/aggregate.py

# 4. 校验（可复现性检查需要本地 clean 快照）
python scripts/check.py --reproducible

# 5. 单元测试
python -m unittest discover -s tests -v
```

只需要 Python 3.10+ 标准库，无第三方依赖。

## 数据口径

- **样本**：公开接口返回的校招/实习岗位，按 `job_id` 去重；国聘按 `is_graduates` / `nature_cn` 过滤。
- **技能匹配**：使用 `data/skills.json` 的 31 组关键词做规则匹配；英文/数字关键词带词边界，中文用子串匹配。
- **任职要求 vs 岗位职责**：优先按“任职要求/岗位要求/职位要求”等标题切分；若未找到章节标题，则记为 `section_unknown`，不计入“仅职责段命中”。
- **学历/经验**：学历字段为空时从正文中的学历措辞推断；经验字段为空时按招聘类型推断（实习→实习、校招→校招）。聚合结果中通过 `education_inferred_jobs` / `experience_inferred_jobs` 报告推断数量。
- **占比分母**：`share_all` 以全部清洗岗位为分母；`share_matched` 以至少命中一项技能的岗位为分母。图表使用哪一分母必须注明。

## 已知局限

- 样本来自少数企业的公开招聘接口，**不是全市场随机样本**；渠道和公司集中度较高。
- 技能为关键词规则匹配，存在误匹配和漏匹配；`skills.json` 是作者整理的词典，不是官方职业标准。
- 学历/经验部分由正文推断，未经人工逐条核验。
- 快照为采集当日状态，岗位可能已下线或变更。
- 来源平台条款尚未逐项确认，聚合数据仅用于学习、研究与可视化展示。

## 许可证

- 代码：MIT（见 `LICENSE`）。
- 聚合数据：来源平台条款未明确；本仓库仅发布聚合统计，不主张对来源数据的独占权利。使用或再分发聚合数据前请阅读 `DATA_LICENSE.md`。
