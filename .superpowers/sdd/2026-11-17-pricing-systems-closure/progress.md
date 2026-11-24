# SDD ledger — plan: docs/superpowers/plans/2026-11-17-pricing-systems-closure.md

Repo: D:\dsh\计价软件   Branch: feat/import-pricing   BASE at start: b8ac5d5
Spec: 无仓库内 spec（`norms/understanding.md` 不在仓库）。依据为 2026-11-17 通读笔记：
  out/reports/通读_GB50500-2008_清单计价规范.md
  out/reports/通读_GB50500-2013_清单计价规范.md
  out/reports/通读_GBT50500-2024_清单计价标准.md
  out/reports/通读_2024配套工程量计算标准.md
  out/reports/通读_江西配套定额与实施文件.md
  out/reports/通读_GBT35296-2017_投资管理软件通用数据.md
  out/reports/三代计价规范对照与差距_20261117.md
→ 无 spec 的 ruling 均为临时 ruling，已在下方逐条署名。

## Pre-flight（冲突扫描）

- Task 1 与 Task 2/4 文件集互不相交：Task 1 只动 tests/test_gbq4_table09.py；
  Task 2 新建 tools/engine/system_registry.py + tests/test_system_registry.py；
  Task 4 新建 docs/superpowers/plans/2017-quota-schema.md。无冲突。
- Task 3 依赖 Task 2 的 `SystemId`/`get_system`；Task 5 依赖 Task 2 与 Task 4 的库结构结论；
  Task 8 依赖 Task 3/5。串行链：1,2,4 → 3 → 5 → 6/7 → 8。
- 仓库起始有 27 项未提交改动（含 Task 1 点名的六份文件），属计划明说的「六份文件未提交」。

## Rulings

- R1: **不另开 worktree，就地在本分支 `feat/import-pricing` 实施。**
  理由：仓库已在特性分支（非 main）；27 项未提交改动里就包含 Task 1 要提交的六份文件，
  另开 worktree 会把它们落在身后。代价：若错，改动留在此分支，可 revert。
- R2: **每任务本地 commit，不 push、不建远端。**
  理由：计划每任务末尾明写 commit；AGENTS.md §7 有提交规范；无远端（0 remote）。
  代价：若错，多余本地提交可由用户 reset。
- R3: **`tools/gbq4/` 属碰撞黑名单**（计划 Global Constraints），本计划一律不改该目录；
  本次批量导出脚本已落在该目录，属既有资产，不动。
- R4: **并行派发限于文件集互不相交的任务**（Task 1 ‖ Task 2 ‖ Task 4）。
  理由：计划各任务独立，且三者写域不重叠；skill 的并行禁令针对的是同文件冲突。
  代价：若错，冲突会在 review 阶段暴露。

## 进度

（逐任务追加）

## Task 4: 只读核查 2017 定额库结构
- 依据：仓库 `out/gld.sqlite` 与 `out/sjms_quota.sqlite` 只读实查（2026-11-17）。
- 结论摘要：`quota`/`consumption`=江西2004/2006 神机妙算序列（24,148/324,243）；
  `norm_item` 含 2017 序列 36,945 条**仅编号+名称**，无消耗量明细；`std_conv` 6,183 条 2017 换算规则；
  `fee2017_tables` 80 行覆盖 2017 费率表；2024 口径在 `out/std/ocr_2024`（OCR 层）。
- 结论对 Task 5 的含义：`jx-2013-2017` 无「2017 消耗量明细」可直接取价 →
  该体系组价若缺 2017 消耗量，必须记 missing 并非 0 退出，**不得回退 tj2005**。
  2017 费用定额确有费率表（fee2017_tables），费用侧可走。

## Task 5: 按体系选库组价（已完成，2026-11-17）
- 新增 `tools/engine/fee_program.py`：三套取费程序分开，费率与基数公式全部取原文，代码里不写死百分数。
  - `jx-2008-2004` ← `out/取费程序_江西2004.csv`（工料法 / 费用文件 / 一般计税 / 13清单04定额家族，
    42 行 Summary、13 个非零费率；临时设施 2.47%、夜间六项 1.75%、管理费 8.03%、附加税 0.628%、
    利润 6.5%、养老 3.25 / 失业 0.16 / 医疗 0.98 / 公积金 0.81 / 意外 0.1 / 排污 0.05、环保文明安全 1.2%、
    销项税 9%）。求值器按依赖递归（费用文件是「父项在前、明细在后」，D 的基数引用 D2）。
  - `jx-2013-2017` ← `out/rates_2017.json`（T01–T04），基数按 `_基数_措施`/`_基数_规费`。
  - `jx-2024-pending` ← 分部分项/措施/其他/增值税/总造价，**无规费**，status 待核实。
- `price_project(project, *, system_id, profession, db_path)`；工程已绑体系与入参不一致 → MixedSystemError。
- **与计划文本的偏离（照实数据改，需用户知悉）**：计划写「2008 体系总键是 K」，
  但江西2004费用文件里 **K 是增值税进项税额、L 是销项税额、M 才是总造价**。
  已把 `PricingSystem.total_key` 设为 `M`、`fee_keys` 改为 A..M，`check()` 用 M 对账，恒等式 0.00。
- `PriceResult` 增 `system_id/status/total_key/missing_items/zero_assumed/labor/material/machine`、
  `missing` 由二元组升为 (清单编码, 定额编号, 原因)。
- `jx-2013-2017` 分支：2017 序列在 `gld.sqlite` 无单位/基价/消耗量 → 全记 missing、status=缺定额价、
  CLI 退出 1；**不回退 2004 库取价**（`result.labor==0` 有测试钉住）。
- CLI 表-04 表头写 体系 id / 清单标准 / 定额序列 / 费用文件 / 费率来源 / 状态；新增「未计取」页。
- 测试：新增 `tests/test_fee_program.py`（12 条）；改 `tests/test_pricing.py`、`test_pricing_cli.py`、
  `test_attach_quotas.py`、`test_pricing_cli_gbq_import.py`、`test_cross_profession_lookup.py`。
- 全量：`pytest tests -q --basetemp=D:\dsh\pytest_tmp` → **251 passed / 2 skipped / 0 failed**。
- **环境坑**：`TEMP/TMP=D:\dsh\_tmp` 时 pytest tmp_path 落在 `_tmp/pytest-*`，
  而 `tools/qa/impact_gate.py`、`fixture_gate` 按设计排除 `_tmp/pytest-*` → 3 条门禁测试会假红。
  跑全量必须加 `--basetemp=D:\dsh\pytest_tmp`（TEMP 仍留 `_tmp`，否则 FDCapture 崩）。
- 未做（保持计划边界）：完整 2024 计算标准组价；`pricing_cli` 并入 `tools/cli.py`。
