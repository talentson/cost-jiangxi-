# SDD progress（接续卡）

更新时间：2026-11-25 09:20
HEAD：以 `git log -1` 为准（本卡证据基线 `7a35361`）
规则：每轮开始读本文件；每轮结束更新「当前阶段 / 下一动作 / 阻塞 / 证据」；阶段未复盘不进下一阶段。
本文件已入库（Q24，`434ef1e`）；仅 `.superpowers/sdd/_scratch/` 忽略。

## 当前阶段

- 设计：Phase 0–1 已批准（2026-11-23，Q16）；**Phase 2+ 待批准**。
- Phase 0：完成（`PHASE0_GATE=PASS`，20 本语料，M1/M3 基线）。
- Phase 1：完成（`phase1_report.md`：644 行、445 可比、273 HIT、172 非 HIT、BUG 0）。
- P2：**未开工**。换算仍 `BLOCKED=CONV_SOURCE`。
- **P0：未通过复盘门**。P0-1/P0-2/P0-3/P0-4/P0-6 已执行；全量测试 2 项失败，P0 门不通过。

## 11-24 基线（历史，已被 Q18 部分取代）

- 当时 HEAD `62ef22e`；工作树 31 项；`.venv`（3.12.15）无 pytest；PATH 3.13 有依赖但 `_pylibs2` 导致收集失败。
- 11-24 06:58–08:39 有 5 个计划外提交（suggest / 缺口 / 异版参照），无对应计划；已在复盘登记。

## P0-1 / P0-2（2026-11-24 12:15 完成）

- 冻结说明：`out/qa/freeze_20261124.md`（F1–F10 禁止项；A1–A7 允许项；解冻条件）。
- 提交边界：`out/qa/commit_plan_20261124.md`（按 HEAD `62ef22e` 重出；34 项 = A 11 / B 18 / C 4 / D 1）。
- 未 `git add` / `commit`；B/C/D 未动。

## P0-2 执行回执（2026-11-24 12:55）

- A 类 11 项已按批次 1–4 提交：`1b53354` / `32de818` / `5de6100` / `5e21faa`。
- Q24：`434ef1e`（79 个文件：`progress.md` + 78 个 sdd 回执 + 仅 sdd 规则的 `.gitignore`）。
- Q18：`ce5c993`（`.venv` 3.12.15 + `requirements.txt` / `requirements-dev.txt` / `requirements.lock` 49 行）。
- 证据：`pip check` = No broken requirements found；`pytest --collect-only` 退出 0；
  核心 6 文件 **33 passed in 14.21s**；OCR **2 passed in 1.64s**。
- 旧 `.venv` 已改名 `.venv_bak_20261124`，未删。

## P0-4 / P0-6 执行回执（2026-11-25 09:20）

### P0-4 `_pylibs2` + 一条命令测试

- 提交：`7a35361 fix(env): _pylibs2 改为 cp 标签感知后备并加一条命令测试`。
- 改动：
  - `tools/engine/ocr_jiangxi_quota.py`：新增 `_runtime_installed()` / `_legacy_inject_path()`；
    仅当 **Python 3.12** 且 site-packages 无可用的 `onnxruntime`（origin 不在 `_pylibs2`）时，
    才把 `_pylibs2` **append** 到 `sys.path`；3.13 不再注入。
  - `tests/test_ocr_quota_parser.py`：新增 `test_legacy_injection_is_cp_tag_aware`。
  - `scripts/test.ps1`：固定 `.venv`、`PYTHONUTF8=1`、`TEMP/TMP=_tmp`、项目内 basetemp；输出 `TESTS=PASS/FAIL`。
- TDD 证据：
  - 先红：`1 failed, 2 passed`（`AttributeError: _legacy_inject_path`）。
  - 后绿：`3 passed in 1.68s`。
- 一条命令门禁：`scripts/test.ps1` 已跑全量，输出 `TESTS=FAIL exit=1`。
- **全量测试结果（2026-11-25，3.12 venv）**：
  - `2 failed, 765 passed, 2 skipped, 2 warnings in 1132.37s (0:18:52)`
  - 失败 1：`tests/test_app_api.py::test_pipeline_creates_xlsx_ods_pdf`，实际只产出 `.xlsx`，缺 `.ods`/`.pdf`。
  - 失败 2：`tests/test_app_api.py::test_audit_export_formats_pdf`，实际只产出 `.xlsx`，缺 `.pdf`。
  - 单独复跑失败 1（清理 soffice 后）：`1 failed in 192.54s`，仍缺 `.ods`；不是并发残留。
  - 判断：与 `_pylibs2` 无关；指向 `app/service.py` 的 LibreOffice 转换调用（默认 profile/未校验产物）。
- **P0-4 结论：实现与脚本完成，但全量未绿，P0 门不通过。**

### P0-6 `out/` 清理候选清单

- 文件：`out/qa/cleanup_candidates_20261125.tsv`。
- 结果：**434 个顶层条目 = keep 8 / review 218 / trash 208**；
  标为 trash 的合计 **1,454,747,325 字节 / 2,253 个文件**。
- 只生成清单，**未删除、未移动任何文件**。

## 下一动作（P0 门未过，不进 P1）

1. 等用户裁决：是否为 LibreOffice ODS/PDF 导出做 P0-4b 修复（改 `app/service.py`，属产品代码变更）。
2. 若批准：先写失败测试（转换失败要报错/必须产出文件），再改调用（隔离 profile、校验产物、失败显式报错），
   重跑全量；`TESTS=PASS` 后才算 P0-4 完成。
3. 若不批准：P0 门保持不通过，记录为已知环境缺陷，不进入 P1。
4. P0-6 清单已出；是否按清单移 `out/_trash` 需用户另行批准（本轮不删）。

## 阻塞

- **P0 门**：全量 2 项 LibreOffice 导出失败（见上），未通过。
- 真实工程 + 造价员复核：未提供（Q20）→ L-1/L-2 无法成立。
- 业务口径：舍入位置、2024 出件、下浮范围、价差是否进基数（Q15/Q21 裁决人未定）。
- 数据侧：594 行缺码映射、可 join 换算表、20 本体系标注、2017 带价书。
- 外部能力：GBQ4/6/7、GSH6、sjms 工程文件直读。
- 协作：工作树仍有 B/C 类未归属改动；单席写域未落成文件级租约。

## 上次证据

- 全量：`2 failed, 765 passed, 2 skipped in 1132.37s`；失败项见 P0-4 回执。
- 核心：`33 passed in 14.21s`；OCR：`3 passed in 1.68s`；`--collect-only` 退出 0；`pip check` 无破损。
- P0-6：`out/qa/cleanup_candidates_20261125.tsv`（434 / 8 / 218 / 208）。
- Git：P0-4 `7a35361`；此前 `1b53354` / `32de818` / `5de6100` / `5e21faa` / `434ef1e` / `ce5c993` / `0fa30ee`。

## 历史（已被取代，仅留档）

- Phase 0：`d79fece` / `2ce6368` / `bbc7c00`；`PHASE0_GATE=PASS`。
- Phase 1：`70794f9`；Phase 2 分段：`9c423d1`。
- 旧卡「HEAD bbc7c00 / 31 项 / .venv 无 pytest / sdd 被忽略」均已被 11-24 Q18/Q24 取代。
- 旧 M3「83/1261、48.2%、unit_mismatch 421」已作废；现行见 `out/qa/recon/metrics.json`。