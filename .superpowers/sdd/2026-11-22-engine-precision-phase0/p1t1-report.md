# Phase 1 Task 1 报告：差异分桶 `diff_classify.py`

> 执行日：2026-11-23。依据 `docs/superpowers/plans/2026-11-23-engine-precision-phase1.md` Task 1。
> 修订：用户 2026-11-23 复核初始 BUG=9 后修正 DATA 口径并重跑（见 §5）。
> 状态：**DONE / 门禁 PASS（bug=0，退出码 0）**。

## 1. 结论

- 新增只读模块 `tools/qa/recon/diff_classify.py`，把 Phase 0 的差异拆成 HIT / ROUNDING /
  DATA / CALIBER / BUG 五桶。
- 初始口径下 BUG=9；经用户逐条复核，9 条都是**源件有效基价与库内基价的相对差**（≤0.0935%），
  不是引擎算术错误。DATA 的「≤2 分/单位」绝对阈值对高基价定额过紧，已改为相对阈值
  `|diff/qty|/base <= 0.001`（≤0.1%），9 条全部重归 DATA。
- 修正后真跑 20 本：可比行 **445** = HIT 273 + 差异 **172**；差异 172 =
  ROUNDING 4 + DATA 37 + CALIBER 131 + BUG 0（仍与 Phase 0 的 172 对上）。
- **BUG=0 表示 L1 算术层未发现引擎错误；解析/换算错读归 CALIBER，需 Phase 2 人工核。**

## 2. 新增 / 变更文件

| 文件 | 说明 |
|---|---|
| `tools/qa/recon/diff_classify.py` | 新增。`classify_row` / `classify_books` / `summarize` / `main`；全程 Decimal，定额库 `mode=ro` |
| `tests/test_recon_diff_classify.py` | 新增。9 用例：5 桶命中 + 新 DATA 真锚 + 大口径仍 CALIBER + 窄窗口 BUG + `summarize` 守恒 + `classify_books` 临时库过滤 |
| `out/qa/recon/phase1_diff.tsv` | 产物。445 数据行，表头 `book_id,code,unit,qty,base,calc,source,diff,bucket,note` |

未改动 `pricing.py` / `cli.py` / `web` / `reports` / `scan_corpus.py` / `baseline_metrics.py`；
未写 sqlite、未装依赖、未提交。

## 3. 测试证据

- 先红后绿：实现前 `ModuleNotFoundError: No module named 'tools.qa.recon.diff_classify'`；
  实现后 `....... [100%]`（7 用例）。
- 口径修正后新增 3 用例（新 DATA 真锚 / 大口径 CALIBER / 窄窗口 BUG）：
  `PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_diff_classify.py -q --basetemp=...\sdd-p1t1fix`
  → `......... [100%]`（9 用例）。
- 两跑一致性：修正后两次真跑产物 SHA256 均为
  `68f95f276333c136f9fed7e7cdf4a0bee113e7d9273fc33c72cba035c9c2aeab`，逐字节一致。

## 4. 修正后真跑分桶计数（20 本）

| 桶 | 条数 | 占可比行 |
|---|---:|---:|
| HIT | 273 | 61.3% |
| ROUNDING | 4 | 0.9% |
| DATA | 37 | 8.3% |
| CALIBER | 131 | 29.4% |
| BUG | 0 | 0% |
| **total** | **445** | 100% |

控制台标记：`DIFF_CLASSIFY_OK total=445 hit=273 bug=0`（退出码 0）。
`summarize` 守恒：445 == 273+4+37+131+0；差异 172 == 4+37+131。

## 5. 规则修正与 9 条重归类

### 5.1 DATA 规则变更

- 旧：`qty>0 and abs(diff/qty) <= 0.02`（每单位绝对差 ≤2 分）
- 新：`qty>0 and base>0 and (abs(diff/qty) / base) <= Decimal("0.001")`
  （源件有效基价 `source/qty` 与库内 `base` 的相对差 ≤0.1%）

依据：`diff = base*qty - source` ⇒ `|diff/qty| = |base - source/qty|`。旧的绝对阈值对
高基价子目（如 base=3775.60）误伤——0.28 元/单位的差仅 0.0074%，却因 >0.02 落入
CALIBER/BUG。改相对阈值后，9 条全部满足 ≤0.1%，归 DATA。其余四桶与顺序不变：
HIT(≤0.01) → ROUNDING(≤0.02) → DATA(相对≤0.1%) → CALIBER(>|source|*0.001) → BUG(其余)。

### 5.2 9 条重归类明细（BUG → DATA）

「源件有效基价」= `source / qty`；「相对差」= `(|diff|/qty)/base`。

| # | 编号 | 库内 base | 源件有效基价 | 相对差 | 新桶 |
|---:|---|---:|---:|---:|---|
| 1 | A4-445 | 3532.42 | 3532.398990 | 0.000595% | DATA |
| 2 | A10-117 | 561.05 | 561.070052 | 0.003574% | DATA |
| 3 | B2-27 | 2799.35 | 2798.714286 | 0.022709% | DATA |
| 4 | A1-203 | 3775.60 | 3775.319207 | 0.007437% | DATA |
| 5 | A1-248 | 13800.38 | 13799.353330 | 0.007439% | DATA |
| 6 | B2-22 | 926.17 | 925.923483 | 0.026617% | DATA |
| 7 | A10-32 | 1483.84 | 1485.227273 | 0.093492% | DATA |
| 8 | C8-155 | 54.44 | 54.419822 | 0.037065% | DATA |
| 9 | C8-157 | 97.90 | 97.879991 | 0.020439% | DATA |

最大相对差 0.093492% < 0.1% 阈值。9 条在 `out/qa/recon/phase1_diff.tsv` 中均已变为
`bucket=DATA`；`note` 保留 `calc/source/diff/qty/lib` 与桶理由，可回表复核。

### 5.3 BUG 桶可达性

新规则下 BUG 仍可达（未删桶，供未来解析缺陷落账）：
- 显式合成不一致：`base=100000, qty=1, source=100100.05` → `|diff/qty|/base=0.0010005>0.001`
  不进 DATA，`|diff|=100.05 <= |source|*0.001=100.10005` 不进 CALIBER → BUG（已入测试）。
- 非可比输入（qty≤0 / base/source 缺失）的防御分支仍记 BUG 并留 note。

真跑中未出现上述情形，故 BUG=0。

## 6. 待决 / 下一动作

- **BUG=0 表示 L1 算术层未发现引擎错误；解析/换算错读归 CALIBER，需 Phase 2 人工核。**
- CALIBER 131 条为换算/不同子目/未计价材等待核差异，本任务不仲裁口径，交由 Task 2
  （2004 三层对账）与 Phase 2 人工复核。
- 本任务只做分桶与证据落盘；不改引擎、不改库、不提交。
