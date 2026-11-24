# SDD ledger — plan: docs/superpowers/plans/2026-11-22-engine-precision-phase0.md

Spec: docs/superpowers/specs/2026-11-22-engine-precision-design.md (v3, approved 2026-11-22)
Branch: feat/import-pricing (not main)
Mode: subagent-driven; user chose "全部完成再提交" (no per-task commits)

## Pre-flight conflict scan

| Pair | Producer → Consumer | Finding |
|---|---|---|
| T1 | env_check → none | self-contained; `check(env)` uses `env if env is not None else os.environ`（不能用 `env or ...`，`{}` 会被误判） |
| T2 → T3 | `read_sheets_with_reader`, `cell_num` → scan_corpus | 允许额外 helper（Task 3 需要 `reader`）；R9 |
| T3 → T4 | `scan_book` dict (rows/t01_rows/t09_rows/blocks) → select | consistent; T4 uses subset |
| T3 → T7 | `scan_dir` → phase0_gate | consistent |
| T4 → T5 | Selection dict → write_tsv | T5 must fill missing COLUMNS with "" |
| T5 → T6/T7/T8 | COLUMNS/read_tsv → consumers | consistent |
| T6 → T7/T8 | `{m1,m2,m3}` → gate/report | consistent |
| T3/T7 | test helper `make_xlsx` | duplicated in plan v1; fixed to `tests/_recon_fixtures.py` |
| T7 | `run_once` needs DB paths | fixed to explicit `quota_db/derived_db` params |
| T6 | `l1_baseline` needs row-level data | fixed: scan_book returns `rows`, metrics consumes books |

Per-task self-consistency: all tests reference only symbols defined in the same task or earlier;
no task both creates and later modifies the same file except T3's helper (moved out).

## Rulings

- R1: 就地执行，不建 worktree — 分支 `feat/import-pricing` 非 main；仓库有他人未提交改动，
  worktree 会落下它们；沿用 2026-11-17 R1。若错，改动留本分支可 revert。
- R2: 不逐任务 commit — 用户选「全部完成再提交」；实现者不得 commit。若错，只能按文件撤销。
- R3: 评审不生成 git diff 包 — 无 commit，累积 diff 会混入他人在改文件；改为 reviewer 直接读
  本任务新增文件与报告。若错，reviewer 可能漏看跨文件影响，由最终整支评审兜底。
- R4: 测试辅助统一 `tests/_recon_fixtures.py::make_xlsx`，禁止复制。
- R5: 表-09 反算留 Phase 1；Phase 0 只统计 comparable。
- R6: 派生库缺 `official_quota_2017` 表时返回 0/0/0，不抛。
- R7: `.xls` 优先 xlrd；读失败回落 `gbq_xls`，并在 scan 结果记 `reader`。
- R8: `check(env)` 用 `env if env is not None else os.environ`。
- R9: 允许 `read_sheets_with_reader` 额外符号（Task 3 要用它记 `reader`）；不算越界。

## Progress

- Setup complete; Task 1 dispatched.
- Task 1: DONE_WITH_CONCERNS（concerns 为本机既有环境缺陷，非本任务）。评审中。
  - R8: `check(env)` 用 `env if env is not None else os.environ`（实现者指出 `env or ...` 会挂，采纳）。
  - 实测环境：`rapidfuzz`、`multipart` 缺失；`_pylibs2` 是 cp312 二进制，插入 sys.path 会打断
    onnxruntime DLL；`onnxruntime 1.30.0` 本身 import 正常。设计 §3 的「onnxruntime 缺失」过时，
    Phase 0 报告按实测写。
- Task 2/3 brief 已备好。
- Task 1: complete (no commits; `tests/test_recon_env_check.py` 7 passed; review clean after fix round 1).
  - 本机实测：`rapidfuzz`、`multipart` 缺失；`_pylibs2` cp312 与 Python 3.13 错配；
    `onnxruntime 1.30.0` 本身 import 正常。设计 §3/记忆已同步修正。
- Task 2 dispatched.
- Task 2: complete (no commits; `tests/test_recon_read_sheets.py` 9 passed; review clean after fix round 1).
  - 行为变更：双读器失败现在抛 `ValueError`（带 xlrd 上下文）；Task 3 必须 try/except 记 `errors`。
- Task 3 dispatched.
- Task 3: DONE_WITH_CONCERNS — 4 tests green；但清单族 `rows` 取的是表-08 清单行（不是表-09 定额行），
  且多专业块 `t04_a` 只取首块。评审中。
- Task 3 review round 1: Needs fixes — Critical 2（清单族表-09、多块 t04_a）+ Important 3
  （测试缺口、t04_total 回落块合计、scan_dir 混合目录）。fix round 1/5 已退回原实现者。
- Task 3: complete (no commits; `tests/test_recon_scan_corpus.py` 10 passed; review clean after 2 fix rounds).
  - 清单族 `rows` 来自专用表-09 解析；多块 `t04_a`=各块和；`t04_total` 只认全局标记。
- Task 4 dispatched.
- Task 4: complete (no commits; 10 passed; review clean).
  - minor (deferred): `file_sha256` 失败时 `book_id` 变成 `A_`，只缺诊断。
  - minor (deferred): `t04_total=""` 未被排除（当前 scan 产 `Decimal|None`，属防御性）。
- Task 5 dispatched.
- Task 5 review round 1: Needs fixes — Critical 1（system 三列空白，未写显式待核实）+
  Important 2（表头自证、Decimal/float 边界）+ 2 Minor。fix round 1/5 已退回原实现者。
- Task 5: complete (no commits; `tests/test_recon_write_manifest.py` 12 passed; review clean after 2 fix rounds).
  - system 三列未判定时写「待核实/未判定（Phase 0 无注释来源）/待核实」；`rows` 列写 `len(rows)`。
- Task 6 dispatched.
- 2026-11-23：OpenCode Go 5 小时额度用尽（评审 subagent 报错）。后续 subagent 改用免费模型
  `opencode-go/hy4-flash-free`；任务与验收口径不变。Task 6 评审已重派。
- Task 6: DONE — 3 tests green；concerns：coverage 按不同编号去重、miss=total-comparable。
- Task 6: complete (no commits; `tests/test_recon_baseline_metrics.py` 8 passed; review clean after fix round 1).
  - 观察（非阻塞）：`l1_baseline` 缺库时全进 miss；`run` 的 M1/M3 total 在空 code/剥换后可能不等。
- Task 7: complete (no commits; `tests/test_recon_phase0_gate.py` 4 passed; review clean after fix round 1).
  - `main()` PASS/FAIL、建目录失败三条路径均有自动测试；默认 DB 路径锚仓库根。
- Task 8 dispatched.
- Task 8: complete (no commits; 3 tests passed; report 6 sections, 20 books, 10 gaps; review approved + 4 Minor fixed).
  - 当前基线：M1 667/1261（52.9%）；M2 2967/3065（96.8%），verified 2961；
    M3 comparable 445/1261（35.3%），hit 273（61.3%），diff 172（DATA/CALIBER/分位取整，Phase 1 归类）。
- 下一步：整支评审 → 出具名提交清单 → 用户逐项批准。
- ⚠ 并发发现（2026-11-23）：HEAD `c0b6188` 已包含 `tests/_recon_fixtures.py` 与 7 个
  `tests/test_recon_*.py`（他人提交），但 `tools/qa/recon/` 模块仍未跟踪；HEAD 上这些测试
  现在 import 不到实现。`tests/test_recon_phase0_gate.py`、`test_recon_report.py` 仍为未跟踪。
  提交清单必须把 `tools/qa/recon/*` 与两个新测试一起纳入，否则 HEAD 是断的。
  `test_unit_factor_formal_path.py` 也已在 HEAD，但 T-002 的实现改动未提交。
- Task 8: complete (no commits; 2 passed; recon 全套 62 passed; RED=ModuleNotFoundError 已捕获)。
  - 真实 `_tmp/nas_xlsx`：`PHASE0_GATE=PASS`；corpus 20 行；`baseline_20261123.md` 六节齐全。
  - M1 667/1261=52.9%；M2 2967/3065 parse_ok、2961 verified + 「2017 金额精度未开工（缺带价书）」；
    M3 comparable 83/1261=6.6%、hit 40/diff 43=48.2%、unit_mismatch 421/huan 199。
  - concerns：报告被并发写覆盖一次已恢复；env_check 实测 rapidfuzz/multipart 已 OK（文档待更新）。
- 2026-11-23（Task 6 单位修复后）：只重跑报告步，`baseline_20261123.md` 已重生；M3 comparable
  83→445（6.6%→35.3%）、hit 40→273（48.2%→61.3%）、diff 43→172、unit_mismatch 421→22、no_qty 0→37；
  M1/M2 不变，`PHASE0_GATE=PASS` 证据沿用未重跑 gate。M3 节新增「差异不是同一类」三条已核实抽样与
  DATA/CALIBER/BUG 分类结论（report.py 最小改动，签名不变）。报告步 EXIT=0，T8 测试 2 passed。
- Fix round 1（2026-11-23）：2 Important + 1 Minor 全修——新增 3 个 `main()` 用例（PASS/两跑不一致/建 out 目录失败）；
  `os.makedirs` 移入保护区，任一失败都打印 `PHASE0_GATE=FAIL`；默认路径锚到仓库根（不随 CWD 漂）。
  4 passed（`sdd-t7-fix`）、相关 recon 全套 60 passed；报告已追加 Fix round 1。未 commit。
- Final review fix（2026-11-23）：2 Important 全修——① 空语料/全不可用 → `EmptyCorpusError` + `PHASE0_GATE=FAIL`
  + 原因「空语料：未选中任何书」，不落全零假产物；② 新增 `excluded.tsv`（四列、确定性排序、superseded 指向胜者），
  `COLUMNS` 16 列未动，三产物参与两跑比对与拷贝，返回增 `excluded` 计数。
  8 passed（`sdd-t7-fix2`）、recon 全套 70 passed；**真实门禁** `--corpus _tmp/nas_xlsx --out out/qa/recon`
  → `PHASE0_GATE=PASS`，`corpus.tsv` 20 数据行、`excluded.tsv` 216 行（92 条 superseded）。报告已追加 Final review fix。未 commit。

## 终态（2026-11-23，整支评审后）

- Phase 0 Task 1–8 完成；整支评审 verdict = READY TO COMMIT；4 条 Important 已修：
  ① 空语料/全不可用 → `PHASE0_GATE=FAIL`（不再静默 PASS）；
  ② 园林 0 本显式披露；
  ③ 清单族 M3 仅约 11/1261 行、表-09 列位仅按锚书验证 → 报告显式写「Phase 1 多书校验后再纳入精度结论」；
  ④ `excluded.tsv` 落地（216 行：superseded 92、priced=0 88、无总价 36）。
- 终验实测：`pytest tests/test_recon_*.py` → **71 passed**；空语料 → FAIL/RC=1；真实语料 → PASS；
  `corpus.tsv` 20 行；报告六节齐全；M1 667/1261、M2 2967/3065、M3 445/1261（35.3%）/hit 273（61.3%）。
- 提交清单：`001-提交清单.md`（A 代码、B 测试、C 文档、D T-002、E 不提交）。
- 阻塞：用户逐文件批准；HEAD `c0b6188` 已有测试无实现，提交 A 之前 HEAD 是断的。
- 已提交（2026-11-23，用户批准「按清单提交，不动 AGENTS.md」）：
  - `d79fece` feat(recon): Phase 0 语料扫描与三层基线（9 模块 + 3 测试）
  - `2ce6368` docs(recon): 设计 v3、Phase 0 计划与反思记忆
  - `bbc7c00` fix(unit-factor): 纠正 prove 脚本口径（T-002）
- 提交后状态：`tools/qa/recon/*`、Phase 0 测试、设计/计划/11-22 记忆均已入库；
  `AGENTS.md`、`out/qa/recon/*`、其他 Agent 改动按要求未提交。

## Phase 1（2026-11-23 起，用户「继续」）
- 计划：`docs/superpowers/plans/2026-11-23-engine-precision-phase1.md`
- P1T1 已派：`diff_classify.py` 把 445 条可比行分成 HIT/ROUNDING/DATA/CALIBER/BUG；
  真跑输出 `out/qa/recon/phase1_diff.tsv`；BUG 必须逐条列证据。
- 下一步（P1T1 后）：`recon_2004.py` L1/L2/L3 块级；清单族表-09 多书校验；Phase 1 报告。
- P1T1 结果（review fix round 2 后）：total 644 = comparable 445 + huan 199；
  可比行 HIT 273 / ROUNDING 4 / DATA 37 / CALIBER 131 / BUG 0（172 差异=4+37+131）；
  199 条「换」显式入表（CALIBER / base,calc,diff=None / note 固定），单列 huan 不进五桶。
  9 条原 BUG 经逐条核实为源件基价差 0.28–1.03 元/定额单位（相对 ≤0.0075%），按「相对差 ≤0.1%」归 DATA。
  **BUG=0 表示「库内基价×数量」与源件金额无未解释残差；本任务未调用引擎，不能据此声称引擎无错。**
  20 本中仅 13 本有 comparable，7 本为 0（名单见 `out/qa/recon/p1t1-report.md` §3）。
- P1T2：`recon_2004.py` 已实现；**L2 可判 0 本**——覆盖不足 12 本（M1 53%，缺码不计价）、
  t04_a 缺 8 本；已把「0/12 假红」改为「可判/覆盖不足/未取到」三分。L3 20/20 覆盖，
  仅差异基线；价差/未计价材/措施未取到 → 桶多为 None，未编造。
- P1T3：清单族表-09 多书解析率诊断进行中。
- P1T3 结果：38 本（37 池 + 锚书）；有定额码的 26 本按定额行解析率 **100%**，12 本 raw=0；
  「131/146 行」是整表行数不是定额行数，解析器未漏行。待裁决：3 本安装三段式码 `8-3-6` + 列偏移、
  5 条「借」码、6 本附表版式 col1、`D6-1124` 越界码。
- Phase 1 总报告：`out/qa/recon/phase1_report.md`。
  L1 644（445 可比 + 199 换）；HIT 273 / ROUNDING 4 / DATA 37 / CALIBER 131 / BUG 0；
  L2 可判 0（覆盖不足 12、t04_a 缺 8）；L3 20/20 仅基线。
  **结论：瓶颈是缺码与抽取，不是引擎乘错数。**
- 待用户决定：① 下一步优先（收窄全覆盖工程 / 补未计价材与价差 / 补缺码映射）；
  ② Phase 1 代码是否提交（diff_classify、recon_2004、2 测试、Phase 1 计划）。
- 已提交 `70794f9` feat(recon): Phase 1 差异分桶与 L2/L3 基线。
- P2T1（用户选「做换算与分段」）：分段已实现——表-01 章标题 → `section=分部分项/技术措施`；
  B10-43 垂直运输 8,821.83 已从 L2 剔除；`t01_fenbu/t01_cuoshi` 落库。
  换算诊断：153 行含换算关键词，45 行改价、25 行同价、83 行库内无编号；家族 44 厚度调整 / 1 材料替换。
  **换算仍不可实现**：`std_conv` 是修缮 2001、`conv_norm_link` 7366 行全 `linked='N'`，
  明示禁止按 rec_id join 定额子目。L2 仍 0 本可判（主体装饰行覆盖 100%、金额覆盖 51.6%）。
- 待用户决定：A. 提供 2004/2017 可 join 的换算规则源；B. 接受 L1 为当前唯一精度门；
  C. 提供一份无换算真实工程；D. Phase 2 分段代码是否提交。


## 接续卡（2026-11-23，Phase 1 Task 1 review fix round 2 后）
- 当前阶段：Phase 0 Task 1–8 已提交（`d79fece`/`2ce6368`/`bbc7c00`）；Phase 1 Task 1 完成，
  review round 1 的 3 Important（plan/spec 口径漂移、措辞夸大、换行走丢弃）已全修，测试绿、
  CLI 两跑一致；**未提交**（逐文件批准）。
- 下一动作：把 P1T1 交评审复核（重点：换行走 `huan` 不进 `caliber`、与 `l1_baseline` 无漂移回归、
  13/20 本披露、BUG=0 新措辞）→ 通过后开 Phase 1 Task 2 `recon_2004.py`（L1/L2/L3 块级、桶和）
  与 Task 3 清单族表-09 多书校验 → 用户逐文件确认 → 授权提交。
- 阻塞：用户逐文件批准提交；真实工程验收锚缺；带价 2017 书缺（M2 只报条目覆盖）；
  舍入位置/2024 出件口径（Q15）待造价工程师裁决；环境整备其余项待决
  （Q13 rapidfuzz/multipart 本次实测已 OK）。
- 证据：`PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_diff_classify.py -q
  --basetemp=...\sdd-p1t1fix2` → **12 passed**；CLI → `DIFF_CLASSIFY_OK total=644 comparable=445
  huan=199 hit=273 rounding=4 data=37 caliber=131 bug=0`，EXIT=0；两跑 SHA256 一致
  `DBB33EC4E3FCC14020431F5184A67FCC1A78D6EC8D3BEF66CA65345B73195312`；
  报告 `out/qa/recon/p1t1-report.md`（含 13/20 本有可比、7 本零可比名单）。
- Concerns：172 条可比差异已全量归入 ROUNDING/DATA/CALIBER，其中 9 条原 BUG 有源件锚；
  199 换行仅归因、不判金额红绿；`calc=base*qty` 为本地算术，本任务未调用引擎，
  禁止写成「引擎无错」。