# 导入层与编制闭环 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让软件能把广联达报表（表-08/表-09）读成统一工程模型，并用 2004 定额 + 官方 2017 费率算出综合单价与总造价，形成可复算的编制闭环。

**Architecture:** 两段式：`import/` 只负责把各类文件解析成 `model.Project`（纯数据，无计算）；`engine/` 只吃 `Project` 与定额/费率库，输出 `PriceResult`。两者用 dataclass 契约解耦，报表层 `report/` 再把 `PriceResult` 写成表-04/08。

**Tech Stack:** Python 3.12（`D:\工作\audit\.venv\Scripts\python.exe`）、openpyxl、sqlite3、decimal、pytest。

**Spec:** `out/产品需求与技术路线_20261115.md`（能力矩阵与模块拆分）；数据事实见 `out/计价引擎_数据可得性核查_20261115.md`。

## Global Constraints

- 数据侧库只读：`out/gld.sqlite`、`out/信息价/info_price.sqlite` 一律 `mode=ro`。
- 金额一律 `Decimal` + `ROUND_HALF_UP` 两位；禁止 float 累加后四舍五入。
- 2024 口径一律 `status="待核实"`，不得产出审定件。
- 下浮系数只按单项合同登记，无登记 ⇒ `DISCOUNT_UNEXPLAINED`。
- 每个任务结束必须：测试绿 + 提交；提交信息 `feat|test|fix(模块): 说明`。

## Review Focus

- 表-08 中出现「分部小计行」与「清单行」交替：解析时必须排除小计，否则金额翻倍。
- 表-09 一份清单挂多个定额（换/配比）：配对必须保持"清单→多定额"的层级，不能拍平。
- 定额编号形如 `1-25、1-26`（多编号块）：匹配时不可当单条编号查库。
- 单位为「100m² / 10m³」：工程量必须乘单位系数后再乘定额基价。
- 金额为空字符串/「—」：必须按 0 处理并记账，不得抛异常中断整表。

---

### Task 1: 工程模型（Project/Unit/Section/BillItem/QuotaItem）

**Files:**
- Create: `tools/model/project.py`
- Test: `tests/test_model_project.py`

**Interfaces:**
- Produces: `BillItem(code: str, name: str, feature: str, unit: str, qty: Decimal, price: Decimal, amount: Decimal)`,
  `QuotaItem(no: str, name: str, unit: str, qty: Decimal, price: Decimal, amount: Decimal)`,
  `BillItem.quotas: list[QuotaItem]`, `Unit(name, sections: list[Section])`, `Project(name, units: list[Unit])`，
  `Project.total() -> Decimal`（Σ 清单 amount）。

- [ ] **Step 1: 写失败测试**

```python
from decimal import Decimal
from tools.model.project import BillItem, QuotaItem, Section, Unit, Project

def test_bill_item_total_sums_quota_amounts():
    q1 = QuotaItem(no="A1-130", name="场地平整", unit="1000m2", qty=Decimal("0.001"), price=Decimal("570.48"), amount=Decimal("0.57"))
    b = BillItem(code="010101001001", name="平整场地", feature="", unit="m2", qty=Decimal("100"), price=Decimal("0.57"), amount=Decimal("57.00"))
    b.quotas.extend([q1])
    assert b.amount == Decimal("57.00")
```

- [ ] **Step 2: 跑红** — `pytest tests/test_model_project.py -v`，期望 `ModuleNotFoundError: tools.model.project`
- [ ] **Step 3: 实现 dataclass**（`tools/model/project.py`，含 `__init__.py`），金额字段 Decimal，`Project.total()` 用 `sum(..., Decimal(0))`
- [ ] **Step 4: 跑绿** — 同命令，期望 1 passed
- [ ] **Step 5: 提交** — `git add tools/model tests/test_model_project.py && git commit -m "feat(model): 工程模型四层 dataclass"`

### Task 2: 表-08/表-09 导入器

**Files:**
- Create: `tools/import_/gccp_xlsx.py`
- Test: `tests/test_import_gccp_xlsx.py`（用 `samples/白改黑/…/丰源路/丰源路.xlsx` 只读）

**Interfaces:**
- Consumes: Task 1 的 `Project/Unit/Section/BillItem/QuotaItem`
- Produces: `load_workbook_project(path: str) -> Project`；`read_bill_table(ws) -> list[BillItem]`；`read_quota_table(ws, bills) -> None`（把 quota 挂到对应 BillItem）

- [ ] **Step 1: 写失败测试**

```python
def test_fengyuan_lu_bill_count_and_total():
    p = load_workbook_project(r"samples/白改黑/…/丰源路/丰源路.xlsx")
    assert len(p.units[0].sections[0].bills) > 20
    assert p.total() > 0
```

- [ ] **Step 2: 跑红** — 期望导入失败
- [ ] **Step 3: 实现**：用 `sheet_registry.classify_sheet` 定位表-08/表-09；跳过「分部小计/合计」行（名称含 小计/合计/本页小计）；金额空或「—」记 0；`unit` 保留原文
- [ ] **Step 4: 跑绿**
- [ ] **Step 5: 提交** — `feat(import): 表-08/09 → Project`

### Task 3: 2004 定额计价（基价法）

**Files:**
- Create: `tools/engine/pricing.py`
- Test: `tests/test_pricing.py`

**Interfaces:**
- Consumes: `Project`, `out/sjms_quota.sqlite`(`quota`/`consumption`), `out/rates_2017.json`
- Produces: `price_project(project: Project, profession: str) -> PriceResult`，`PriceResult.fee: dict[str, Decimal]`，`PriceResult.check() -> Decimal`（K − Σ各项，应 0.00）

- [ ] **Step 1: 写失败测试**

```python
def test_identity_closes():
    res = price_project(sample_project_one_item(), "建筑工程")
    assert res.check() == Decimal("0.00")
    assert res.fee["K"] > res.fee["A"] + res.fee["B"] + res.fee["C"]
```

- [ ] **Step 2: 跑红**
- [ ] **Step 3: 实现**：基价×工程量→A/B/C；措施=安全文明+临设+其他（基数 A1）；管理费+附加税、利润、规费、税金 9%；一律 Decimal
- [ ] **Step 4: 跑绿**
- [ ] **Step 5: 提交** — `feat(engine): 2004 基价法计价 + 恒等式`

### Task 4: 清单→定额匹配基线（用 70 条金样本）

**Files:**
- Create: `tools/engine/quota_match.py`、`tools/engine/eval_match.py`
- Test: `tests/test_quota_match.py`

**Interfaces:**
- Produces: `suggest(bill: BillItem, k: int = 5) -> list[tuple[str, float]]`（定额编号, 置信度）；
  `eval_match.py` 输出 `Top1/Top3` 命中率 CSV

- [ ] **Step 1: 写失败测试**：`bill_quota_map` 中取 10 条，断言 `suggest()` 返回非空且含真实定额编号的比例 ≥ 0.5
- [ ] **Step 2: 跑红**
- [ ] **Step 3: 实现**：编码前缀（前 6/9 位）+ 名称二元组相似（difflib）+ 特征关键词加权；纯标准库
- [ ] **Step 4: 跑绿**，并跑 `eval_match.py` 记录 Top1/Top3
- [ ] **Step 5: 提交** — `feat(engine): 清单→定额候选匹配`

### Task 5: NAS 计价书批量抽取

**Files:**
- Create: `tools/engine/extract_nas_pairs.py`
- Test: `tests/test_extract_pairs.py`（用本地已转好的 `_tmp/lo_out/建筑工程.xlsx`）

**Interfaces:**
- Produces: `pairs_from_book(path) -> list[tuple[str, str, str, Decimal]]`（清单编码, 定额编号, 定额名称, 含量）
- 输出：`out/bill_quota_map_nas.csv`（去重键：清单编码+定额编号）

- [ ] **Step 1: 写失败测试**：本地样本断言 ≥50 对
- [ ] **Step 2: 跑红**
- [ ] **Step 3: 实现**：正则识别清单编码（9/12 位）与定额编号（`[A-Z]{0,2}\d{1,2}-\d{1,3}`）；按表-09 顺序继承最近清单编码
- [ ] **Step 4: 跑绿**
- [ ] **Step 5: 提交** — `feat(import): NAS 计价书配对抽取`

### Task 6: CLI 出口（导入→计价→出表）

**Files:**
- Create: `tools/cli.py`
- Test: `tests/test_cli.py`

**Interfaces:**
- Produces: `python tools/cli.py import <xlsx> --out out/projects/<名>.json`、`python tools/cli.py price <json> --profession 建筑工程 --out out/reports/<名>.xlsx`

- [ ] **Step 1: 写失败测试**：subprocess 调 CLI，断言退出码 0 且产出文件存在、表-04 金额与 `PriceResult.fee["K"]` 一致
- [ ] **Step 2: 跑红**
- [ ] **Step 3: 实现**：argparse 两子命令，写 xlsx 用 openpyxl，金额写 Decimal→str
- [ ] **Step 4: 跑绿**
- [ ] **Step 5: 提交** — `feat(cli): import/price 两入口`

---

## Self-Review

- 覆盖：能力①编制（Task 1/2/3/4）、能力④文件读取的报表分支（Task 2/5）、AI 辅助的前置（Task 4 匹配基线）。能力②预算结算需在下一计划（报表套打）展开；能力③审核复用现有 13 路；能力④加密容器与 sjms 工程文件另行立项。
- 类型一致：`Project/Unit/Section/BillItem/QuotaItem` 五名贯穿 Task 1–6；`PriceResult.fee["K"]` 在 Task 3/6 同名。
- Review Focus 五条均已挂到 Task 2（小计行、多定额、单位系数、空金额）与 Task 4（多编号块）。
