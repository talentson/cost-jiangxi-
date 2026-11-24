# Task 6 报告：基线指标 M1/M2/M3（只读库）

日期：2026-11-22　执行：subagent（T6）　状态：**停在绿，未提交**（用户 2026-11-22 选「全部完成再提交」）

## 文件
- 新建 `tests/test_recon_baseline_metrics.py`（3 个失败用例，按 brief 原样）
- 新建 `tools/qa/recon/baseline_metrics.py`（`coverage` / `official_2017` / `l1_baseline` / `run`）
- 未改 `pricing.py`、`scan_corpus.py`、`read_sheets.py`；未写任何真实 sqlite；未装依赖；未 commit。

## Step 1 写失败测试
`tests/test_recon_baseline_metrics.py` 3 个用例与 brief §Step 1 逐字一致：
`test_coverage_counts_hit_and_miss`、`test_official_2017_missing_table_returns_zeros`、
`test_l1_comparable_excludes_huan_and_unit_mismatch`。
用例一律用 `tmp_path` 建临时 sqlite，不碰 `out/*.sqlite`。

## Step 2 跑红（证据）

命令：
```
PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_baseline_metrics.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t6
```
输出（3 failed，EXIT=1）：
```
FFF                                                                      [100%]
E   ModuleNotFoundError: No module named 'tools.qa.recon.baseline_metrics'
... 三处分别落在 line 7 / 19 / 27
=========================== short test summary info ============================
FAILED tests/test_recon_baseline_metrics.py::test_coverage_counts_hit_and_miss
FAILED tests/test_recon_baseline_metrics.py::test_official_2017_missing_table_returns_zeros
FAILED tests/test_recon_baseline_metrics.py::test_l1_comparable_excludes_huan_and_unit_mismatch
Exit code: 1
```
符合预期 `ModuleNotFoundError: tools.qa.recon.baseline_metrics`。

## Step 3 实现要点（口径裁决，留痕）
- 所有库一律 `file:<path>?mode=ro`（`uri=True`，Windows 反斜杠转正斜杠，与 pricing.py 一致）；只 `SELECT`，无 `INSERT/UPDATE/DELETE/CREATE/commit`。
- 编号剥离：`re.compile(r"换.*$")`（即 brief 的 `re.sub(r"换.*$", "", code)`）。
- 单位归一：`from tools.engine.pricing import _unit_key`（只 import，未改动）。
- 金额：`Decimal(str(v))`，`abs(base*qty - amount) <= Decimal("0.01")`，**全程无 float**；
  `rate` 用 `Decimal(...).quantize(0.1, ROUND_HALF_UP)` → 一位小数百分比，`comparable==0` → `"未取到"`。
- **`coverage` 域裁决**：`total/hit/miss/by_lib` 一律以「去重后的不同编号」为域。
  理由：`run` 会拼 20 本 rows，同一子目反复出现，按「行」计会被重复号绑架；
  spec M1 要的是「覆盖比例 + 缺口清单」，按不同编号计才成立；按行的金额判红由 M3 负责。
  `by_lib` = 每个库命中的不同编号数（同号落多库则各库各记 1），按库名 `sorted` 保证确定性。
- **`official_2017`**：`total`=行数，`parse_ok`=parse_ok=1 行数，`verified`=parse_ok=1 且 name/unit 都非空；
  表不存在 → 0/0/0 不抛（额外：库文件也不存在时同样 0/0/0，缺源不崩整轮）。
- **`l1_baseline`**：一行进 `comparable` 需同时满足：原编号不含「换」、剥换后**唯一命中**、
  单位归一一致、`qty>0`、`amount` 非空（且库内基价可解析）。`miss = total - comparable`
  （含缺源 / 口径 / 单位不符 / 歧义），`comparable = hit + diff`，恒等式闭合。
- **「唯一命中」口径**：命中行按（归一单位, 基价）去重，恰 1 组算唯一；重号且**价不同**判歧义
  不静默取一条；重号同价同单位视为一条（不制造噪声）。此口径仅**参考**
  `test_ambiguous_quota.py`「重号且价不同→歧义」的精神，**并非复用**
  `pricing.py::_lookup_quota` 的单库 `(库,编号)` 判歧义实现——本模块跨库按 (单位,基价) 去重，更严。
- `run(books, quota_db, derived_db)`：拼所有 `book["rows"]` 算 M1（取 codes）/M3（取 rows），M2 只查派生库。

## Step 4 跑绿（证据）

命令（brief 原样；pyproject `addopts=-q` 叠加命令行 `-q` 实际为 `-qq`，只显进度点）：
```
PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_baseline_metrics.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t6
```
```
...                                                                      [100%]
EXIT=0
```
为拿到显式计数，覆盖 `addopts` 复跑：
```
PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_baseline_metrics.py -o addopts="" --basetemp=...\sdd-t6
```
```
collected 3 items
tests\test_recon_baseline_metrics.py ...                                 [100%]
============================== 3 passed in 0.47s ==============================
EXIT=0
```
符合 brief 预期 `3 passed`。

## Step 5 自审（对照 4 个关注点 + 补充）
一次性诊断脚本（临时 sqlite，位于 basetemp，不入库）实测输出：
```
coverage                     {'total': 3, 'hit': 2, 'miss': 1, 'by_lib': {'tj2005': 2, 'zs2005': 1}}
coverage_deterministic       True                       # 输入倒序两跑结果一致
official_with_table          {'total': 5, 'parse_ok': 4, 'verified': 2}
official_missing_table       {'total': 0, 'parse_ok': 0, 'verified': 0}
official_missing_file        {'total': 0, 'parse_ok': 0, 'verified': 0}
l1_baseline                  {'total': 7, 'comparable': 3, 'hit': 2, 'miss': 4, 'diff': 1, 'rate': '66.7%'}
dec_no_float                 True
unit_key_ok                  True                       # _unit_key('立方米')==_unit_key('m³')=='m3'
run_keys                     ['m1', 'm2', 'm3']
run_m1_m3_match              True
SELFREVIEW_OK
```
- **Decimal / 无 float**：模块内 grep `float(`/`INSERT|UPDATE|DELETE|CREATE|commit` 无匹配；
  比较 `abs(base*qty - amount) <= Decimal("0.01")` 全 Decimal；`rate` 亦 Decimal quantize。
  `0.01` 边界实测：diff 恰 `0.01` → `hit`，`0.02` → `diff`（l1 结果 hit=2/diff=1 印证）。
- **by_lib 确定性**：集合只用于计数，最终按库名 `sorted` 输出；输入倒序两跑 `True`。
  跨库同号（`A1-1` 落 tj2005+zs2005）两库各记 1，去重后 `by_lib={'tj2005':2,'zs2005':1}`。
- **缺表处理**：`official_2017` 表不存在 / 库文件不存在均返回 0/0/0，不抛（brief 硬要求）。
- **唯一命中**：同库重号不同价（`2-74`:887.33/1157.75）被判歧义不进 comparable；
  跨库同号同价同单位（`A1-1`）正常进 comparable。
- **宽容输入**：测试用字符串、真实 `rows` 为 `Decimal|None`，`_dec` 两者都吃（诊断含 Decimal 输入）。
- **`run` 接线**：m1/m2/m3 三键齐全且与直接调用结果一致。
- **没碰的边界**：`git status` 显示本会话另有大量他人未提交改动（多 subagent 并行：
  `tools/qa/recon/` 整个目录为未跟踪、多个 `test_recon_*.py`、以及若干既有 `.md`/引擎文件 M）。
  依全局纪律 §5「发现他人未提交改动，不抢改、不覆盖」：T6 仅新增自己两个文件，未触碰他人改动，
  **未执行任何 git add/commit**。

## 关注点 / 待决
1. `coverage` 的「去重 vs 按行」口径：brief 未明写 `total` 是否按行，spec M1 写「定额行」。
   本实现按**不同编号**去重（裁决与理由见 Step 3）。若上游希望按「行」计覆盖率，需回改 `coverage`
   的 `total/hit/miss`（`by_lib` 明确是「不同编号数」不变）。此点建议 Task 7/Chief 复核确认。
2. `l1_baseline` 的 `miss = total - comparable` 为「非 comparable 全归入 miss」；brief 未在用例中断言 `miss`。
   若后续要细分 `MISSING/CALIBER/DATA`（spec §5.4），需扩展返回结构。
3. M1 从 `rows` 取全部 code（含「换」行也剥后缀参与覆盖），M3 才排除「换」行——两指标域不同，属预期。
4. 真实 `out/gld_derived.sqlite` / `out/sjms_quota.sqlite` 本任务仅按列名读取（`SELECT 编号,单位,基价`、
   `SELECT parse_ok,name,unit`），未做全量跑分；全量基线由 Task 7/8 组装。

---

# Fix round 1（2026-11-23）

Review 结论「Needs fixes」：2 Critical + 2 Important + 3 Minor，**全部已修**。
上文「关注点 / 待决」第 1、2 条由 review 裁决关闭（不再待决）。

## 逐项修复

| # | 级别 | 修复 |
|---|------|------|
| 1 | Critical | `coverage` 改为**按行**：`total=len(剥换后非空 codes)`、`hit`/`miss` 含重复号；`by_lib` 仍按不同编号每库各记 1（该部分 review 确认正确，未改）。 |
| 2 | Critical | `l1_baseline.miss` 仅「库内查不到」；新增 `not_comparable` 五类分列：`huan/unit_mismatch/no_qty/no_amount/ambiguous`，恒等式 `total == comparable + miss + sum(not_comparable)` 由「每行恰好入一桶」保证。 |
| 3 | Important | 新增 5 个回归用例（见下），覆盖重复号按行、miss 口径、五类原因互斥、缺库 error、损坏库抛错。 |
| 4 | Important | `_connect_ro` 不再吞 `sqlite3.Error`：文件不存在 → `error="缺库：<path>"` + 0 计数；其余（锁/损坏/权限）→ `RuntimeError`（含原始原因）。`coverage` 返回增 `"error": ""`。 |
| 5 | Minor | 新增 `_load_rows_ro(db_path, columns, table)`，M1/M2/M3 共用的唯一「只读打开 + 按列名 SELECT」入口。 |
| 6 | Minor | `run` 从同一份（过滤非 dict 的）`rows` 派生 codes 与 rows；诊断实测 m1.total == m3.total == 3。 |
| 7 | Minor | 更正本报告原「沿用 `pricing.py::_lookup_quota`」措辞（见上文 Step 3 已改）：仅参考精神，不复用其单库实现。 |

`not_comparable` 判定顺序（互斥）：原码含「换」→ huan；库内 0 候选 → miss；候选 >1 → ambiguous；
单位归一不符 → unit_mismatch；qty 缺失/非正 → no_qty；amount 缺失 → no_amount；否则 comparable。
基价不可解析的行不构成候选 → 归入 miss（库内查不到可用价），保证恒等式闭合。

## 覆盖用例（新增 5 个，连同 brief 原 3 个共 8 个）

- `test_coverage_counts_rows_including_duplicates`：`["A1-1","A1-1","A1-9"]` → total=3/hit=2/miss=1/by_lib={'tj2005':1}。
- `test_l1_not_comparable_breakdown_and_invariant`：brief 5 行 → comparable=2/hit=1/diff=1/miss=1，
  `not_comparable={'huan':1,'unit_mismatch':1,'no_qty':0,'no_amount':0,'ambiguous':0}`，恒等式 + rate `"50.0%"`。
- `test_l1_all_not_comparable_reasons_are_disjoint`：五类原因各 1 + miss 1 + comparable 1，验证互斥与恒等式（rate `"100.0%"`）。
- `test_coverage_missing_db_reports_error`：缺库 → 0 计数 + `error` 含「缺库」，不抛。
- `test_coverage_corrupt_db_raises_runtimeerror`：损坏库 → `RuntimeError("只读读取失败：…")`，不当 0。

## 跑绿证据（Fix round 1）

命令（review 指定；`-q` 与 pyproject `addopts=-q` 叠加为 `-qq`，只显进度点）：
```
PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_baseline_metrics.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t6-fix
```
```
........                                                                 [100%]
EXIT=0
```
显式计数复跑（`-o addopts=""`）：
```
collected 8 items
tests\test_recon_baseline_metrics.py ........                            [100%]
============================== 8 passed in 0.48s ==============================
EXIT=0
```
补充诊断（临时 sqlite，不入库）：`RUN_TOTALS_AGREE_OK`，m1/m3 total 均为 3，M3 恒等式成立。

## 收尾状态
- 未写任何真实 sqlite；未装依赖；未改 `pricing.py` / `scan_corpus.py` / `read_sheets.py`；**未 commit**。
- 模块内 grep `float(` / `INSERT|UPDATE|DELETE|CREATE TABLE|commit` 均无匹配。
- 工作区仍有并行 subagent 的他人改动；依纪律 §5 未抢改、未覆盖。

---

# Fix round 2 — unit factor（2026-11-23）

## 问题（真实语料实测暴露的测量 bug）

`out/qa/recon/metrics.json` 修复前：M3 total=1261，comparable=83（6.6%），hit=40（48.2%），
`unit_mismatch=421` / `huan=199` / `miss=558`。

根因：源件行单位写的是**定额单位**（`100m2` / `10m3` / `1000m3`），数量 qty 已按该单位计；
`quota.单位` 却是**基单位**（`m2` / `m3`），倍数单列在 `quota.单位系数`。
原 `l1_baseline` 直接比 `_unit_key(row_unit)` 与 `_unit_key(quota_unit)`，
把 `100m2` vs `m2` 误判为 `unit_mismatch`，使 421 行（多数是倍数单位）被挡在 comparable 外。

锚：A1-1，源单位 `100m2`、qty `38.406`、库内 base `238.53`、
amount `9160.98`；`238.53 × 38.406 = 9160.98318`，差 `0.00318 ≤ 0.01` → 应 comparable+hit。

## 修复

1. 新增 `_UNIT_MULTIPLIER = re.compile(r"^\s*\d+(?:\.\d+)?\s*")` 与 `_base_unit(unit)`：
   先剥**最前面**一个整数/小数 + 空白，再走 `_unit_key`。
   `100m2→m2`、`10m3→m3`、`1000m3→m3`、`100m²→m2`、`m2→m2`、`t→t`。
   本语料无「真实单位 token 自带前导数字」，故不做更细词法；`m2` 的 `2` 不在串首不会被剥。
2. `l1_baseline` 的候选键与行单位门禁统一改用 `_base_unit`（不再用 `_unit_key` 直接比）。
3. **金额比较不动**：仍 `base × qty`，qty 已是定额单位量、倍数已含其中，不再除 `单位系数`。

## 覆盖用例（新增 3 个，共 11 个）

- `test_base_unit_strips_leading_multiplier`：8 组映射表，含 `100m2/10m3/1000m3/100m²/m2/t/12.5m2/"100 m3"`。
- `test_l1_unit_factor_anchor_is_comparable_hit`：单 A1-1 行 `100m2/38.406/9160.98` →
  `comparable=1, hit=1, diff=0, miss=0, not_comparable.unit_mismatch=0`。
  **夹具带来源**（2026-11-23 实跑归因），base/qty/amount 同一次实测同组闭合，不跨组拼对。
- `test_l1_real_unit_mismatch_still_rejected`：A1-2 行 `m2` vs 库 `m3` → `unit_mismatch=1`，
  证明剥倍数不掩盖真单位不符。

## 证据

单元测试（review 指定命令）：
```
PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_baseline_metrics.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t6-fix2
...........                                                              [100%]
EXIT=0
```
显式计数：`collected 11 items` → `11 passed in 0.72s`（EXIT=0）。

真实流水线（未改报告生成器）：
```
PYTHONIOENCODING=utf-8 python tools/qa/recon/phase0_gate.py --corpus _tmp/nas_xlsx --out out/qa/recon
PHASE0_GATE=PASS
EXIT=0
```

## 新 M3（out/qa/recon/metrics.json）

| 指标 | 修复前 | 修复后 |
|---|---|---|
| total | 1261 | 1261 |
| comparable | 83（6.6%） | **445（35.3%）** |
| hit / diff | 40 / 43 | **273 / 172** |
| 域内 rate | 48.2% | **61.3%** |
| miss（库内查不到） | 558 | 558（不变） |
| unit_mismatch | 421 | **22** |
| huan | 199 | 199（不变） |
| no_qty | 0 | 37 |
| no_amount / ambiguous | 0 / 0 | 0 / 0 |

恒等式复核：`445 + 558 + (199+22+37+0+0) = 1261` ✓。
`no_qty` 由 0 升 37 是修复的连带效应：旧口径下这些行先被 `unit_mismatch` 截住，
单位归一后暴露出真实缺数量；分类顺序未改（huan→miss→ambiguous→unit→qty→amount）。
M1 / M2 不受影响（667/1261、parse_ok 2967/3065、verified 2961）。

## 收尾
未写 sqlite；未装依赖；未改 `pricing.py` / `scan_corpus.py` / `read_sheets.py` / 报告生成器；未 commit。
