# 引擎精度 Phase 1（2004 三层对账与差异归类）Implementation Plan

> 用户 2026-11-23「继续」。设计依据 `docs/superpowers/specs/2026-11-22-engine-precision-design.md` v3 §5/§9。
> Phase 0 已提交：`d79fece` / `2ce6368` / `bbc7c00`。

**Goal:** 把 Phase 0 的 172 条可比差异归到 `DATA / CALIBER / BUG`，并显式列出 199 条「换」行（Phase 2 重算），给出 2004 的 L1/L2/L3 块级对账；
**BUG 必须为 0**，其余差异逐条有证据与责任方。

**Architecture:** 新增只读模块 `tools/qa/recon/diff_classify.py` 与 `tools/qa/recon/recon_2004.py`；
复用 Phase 0 的 `scan_corpus` / `select_corpus` / `baseline_metrics`，不改 `pricing.py`。

## Global Constraints
- 只读库；不改 `pricing.py` / `cli.py` / `web` / `reports`；不写 sqlite；不解密；不提交（逐文件批准）。
- 测试 `PYTHONIOENCODING=utf-8` + 独立 basetemp。
- 差异码只用 `DATA / CALIBER / BUG`；`BUG` 必须能复现为「基价×数量与源件同口径却不等」。

## Task 1: 差异分桶 `diff_classify.py`
**Files:** create `tools/qa/recon/diff_classify.py`, `tests/test_recon_diff_classify.py`; output `out/qa/recon/phase1_diff.tsv` + `.md`.
**Interfaces:**
- `classify_row(row, quota_row) -> dict`：返回 `bucket/calc/source/diff/note`。
- `classify_books(books, quota_db) -> list[dict]`；`summarize(rows) -> dict`。
规则（按顺序）：
1. `HIT`：`|calc-source| <= 0.01`；
2. `ROUNDING`：`<= 0.02`（分位取整）；
3. `DATA`：`qty>0` 且 `base>0` 且 `(|diff/qty|/base) <= 0.001`（源件有效基价与库内基价**相对差** ≤0.1%）。
   理由：源件基价与库内基价相对差 ≤0.1% 归 DATA；9 条原 BUG 属此类（旧「≤2 分/单位」绝对阈值作废）。
4. `CALIBER`：`|diff| > max(0.02, |source|*0.001)`（换算/不同子目/未计价材）；
5. `BUG`：其余（必须逐条人工复核后才能保留）。
**Tests:** 5 个合成行各命中一个桶；含「换」行显式入表（CALIBER / base,calc,diff=None）；
`summarize` 两条恒等式守恒（`total==comparable+huan`、`comparable==五桶和`）；可比行数与 `l1_baseline` 无漂移。
**Gate:** 真跑 20 本，输出 644 行（445 可比分桶 + 199 换单列）；`BUG` 条数逐条列证据，不允许「未归类」。

## Task 2: 2004 三层对账 `recon_2004.py`
**Files:** create `tools/qa/recon/recon_2004.py`, `tests/test_recon_recon_2004.py`.
- L1：按书/族/块统计 comparable/hit/diff（复用 Task 1 分桶）；
- L2：取费表族 `t04_a` 或 `blocks[*].a`；清单族 `t04_a`；与引擎 A 比；
- L3：`t04_total` 与引擎 total 比；加项桶和校验（价差是「其中」行，不加）。
- 输出 `out/qa/recon/phase1_2004.md`；`BUG=0` 才 PASS。

## Task 3: 清单族表-09 多书校验
**Files:** modify `tools/qa/recon/scan_corpus.py` only if a real layout defect is proven; else report limitation.
- 抽 3 本清单族书，对比 表-09 行数与解析出的定额行数；若 <50%，改表头列位检测（按 `编码/定额单位/数量/人工费/材料费/机械费/合价` 表头定位）。
- 输出每本的解析率；未达标列入缺口，不硬凑。

## Task 4: Phase 1 报告与复盘
- `out/qa/recon/phase1_report.md`：644 行分桶（445 可比 + 199 换）、L1/L2/L3、BUG 清单、未达标项、下一轮。
- 更新 `.superpowers/sdd/2026-11-22-engine-precision-phase0/progress.md` 接续卡。
- 门禁：两次连跑一致；`BUG=0` 或逐条挂账；不提交。

## 验收
- 644 行全部有归属：445 可比行归 `HIT/ROUNDING/DATA/CALIBER/BUG` 之一，199 换行单列 `huan`（bucket=CALIBER，Phase 2 重算），无「未归类」；
- L2/L3 差异桶和 = 总差；价差不重复计入；
- 清单族解析率有数、有披露；
- 所有新增测试绿；不碰引擎产品代码。
