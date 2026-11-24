# Phase 1 Task 2 brief — 2004 L2/L3 块级对账

## Goal
用 Phase 0 的 20 本语料，给出 2004 的 L1/L2/L3 三层对账；L1 复用 `phase1_diff.tsv` 的分桶，
L2 比「直接工程费/分部分项」，L3 比「总造价」，差异必须能拆桶且不把价差当加项。

## Files
- Create `tools/qa/recon/recon_2004.py`
- Create `tests/test_recon_recon_2004.py`
- Output `out/qa/recon/phase1_2004.md` + `out/qa/recon/phase1_2004.tsv`

## Interfaces
- `build_project(book: dict, profession: str) -> Project`：把 scan_book 的 `rows` 转成
  `BillItem(code="BOOK", qty=1)` + 每条 `QuotaItem(no=code, qty=row.qty)`；不编造 price/amount。
- `compare_book(book: dict, profession: str) -> dict`：
  `{"book_id","family","profession","l1_total","l2_engine","l2_source","l2_diff","l3_engine","l3_source","l3_diff","buckets": {...}}`
- `run(manifest_rows: list[dict], quota_db: str) -> list[dict]`；`render(rows) -> str`。
- `main(argv)`：`--manifest out/qa/recon/corpus.tsv --out out/qa/recon/phase1_2004.md`。

## 口径
- L1：`phase1_diff.tsv` 的 total/hit/rounding/data/caliber/bug（按 book_id 汇总）；
- L2：引擎 `price_project(project, system_id="jx-2008-2004", profession=...)` 的 `fee["A"]`
  对比书级 `t04_a`（多块书 `t04_a` 已是各块 A 之和）；
- L3：引擎 `total()` 对比 `t04_total`；差异桶：
  `价差`（源件有价差、引擎未接）、`未计价材`、`措施`、`规费/税率`、`DATA`、`BUG`；
  **价差是「其中」项，不得加进总差桶和**；桶和 = `l3_engine - l3_source`，否则报告不成立。
- L3 只作「差异存在」的基线，不据此判引擎对错；L2 才判 ±0.01。

## Tests
- 合成一本书：2 条定额行，`t04_a = base1*qty1 + base2*qty2`，引擎 A 相同 → l2_diff=0。
- 多块书：`t04_a` 为两块之和；`blocks[*].a` 不被改写。
- L3 桶和恒等式：给定差异与桶，和必须闭合；价差不计入加项。
- `render` 含 `## L1` / `## L2` / `## L3` / `## 差异桶` 四节。

## Gate
- 20 本全部有 L1/L2/L3 行；
- L2 差异 ≤0.01 的书占比如实报告；
- 每个 L3 差异有桶，桶和闭合；
- 两次连跑一致；不改 `pricing.py`；不提交。

## Constraints
- 只读 sqlite；`PYTHONIOENCODING=utf-8`；独立 basetemp；不改 Phase 0 已提交模块。
- 若某本书缺 `t04_a`/`t04_total`，记 `未取到`，不猜 0。
