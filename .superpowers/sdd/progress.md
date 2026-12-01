# SDD progress（接续卡）

更新时间：2026-12-01（T-20261201-001 2017 名称来源修正：note/来源列同源、core 931 passed）
HEAD：以 `git log -1` 为准（本卡证据基线 `2c9d326`）
规则：每轮开始读本文件；每轮结束更新「当前阶段 / 下一动作 / 阻塞 / 证据」；阶段未复盘不进下一阶段。
本文件已入库（Q24，`434ef1e`）；仅 `.superpowers/sdd/_scratch/` 忽略。

## 12-01 T-20261201-001 2017 定额名称来源修正（完成，待提交）

- 问题：`app/service.py` health note 仍写「名称取自同页 OCR」；`quota_2017_full.来源` 14,313 行全带「OCR名称」。
- 只读复算：总行 14,313；书↔库+同号+同名且长度 ≥4 = **14,212**；不卡长度 = 14,213，差 1 行为房建 5-447「天沟板」（3 字）；无同编号 101、同号异名 0。
- 根因：`build_2017_full.py` 组装时写死来源；后续 `ocr_line`/`std17`/`import_glodon_2017` 只改名称不改来源；health note 硬编码。
- 修复：新增 `tools/engine/quota_2017_source.py`（唯一判定实现）+ `recompute_2017_source.py`（备份/分布/幂等）；`import_glodon_2017.py` 覆盖名称后刷新来源；`service.health()` 增加 `full_name_from_glodon` 并由同源函数生成 note。
- 数据：改前备份 `out/qa/backup_sjms_quota_pre_2017source_20261201_112333.sqlite`（162.7 MB）；改后 广联达 14,212 / OCR 101；重跑 `changed=0`。
- 环境堵点：`.venv` SQLite 3.53.1 在本机只读连接无法落临时文件，大 `GROUP BY` 报 `unable to open database file`；已在 `service.health()` 与 `info_price._con()` 加 `PRAGMA temp_store=MEMORY`，PATH 3.13.7 无此问题；其他只读大分组仍可能中招，建议单独立任务统一收口。
- 门禁：`scripts/test.ps1 -Tier core` → `931 passed, 2 skipped, 30 deselected, 2 warnings in 199.19s`，`TESTS=PASS`，basetemp `out/qa/pytest_full_20261201_112807`。
- 证据：`docs/superpowers/specs/2026-12-01-2017名称来源口径-design.md`、`docs/superpowers/plans/2026-12-01-2017名称来源修正.md`、`.superpowers/memory/2026-12-01-T-20261201-001-名称来源修正.md`、`tests/test_quota_2017_name_source.py`（5 passed）。
- 下一动作：逐文件提交；用户决定是否统一收口只读连接 temp_store，以及是否给 `2017三费提取报告.md` §四加「已被 §11.4 取代」指针。

## 当前阶段

- 设计：Phase 0–1 已批准（2026-11-23，Q16）；**Phase 2+ 待批准**。
- Phase 0：完成（`PHASE0_GATE=PASS`，20 本语料，M1/M3 基线）。
- Phase 1：完成（`phase1_report.md`：644 行、445 可比、273 HIT、172 非 HIT、BUG 0）。
- P2：**未开工**。换算仍 `BLOCKED=CONV_SOURCE`。
- **P0：未通过复盘门**。P0-1/P0-2/P0-3/P0-5 完成；P0-4 代码/脚本已落地但全量 2 项失败；P0-6 只出清单，未清理。
- **11-25 复盘已完成**：`.superpowers/memory/2026-11-25-复盘与落地计划.md`；新增 Q27–Q33 待裁决。
- **计划 v1 仍为草案**；v2 见 `docs/superpowers/plans/2026-11-25-落地执行计划-v2.md`（待批准）。

## 11-25 本轮实测（P0-4b 根因）

- 单独复现：`tests/test_app_api.py::test_pipeline_creates_xlsx_ods_pdf` 仍失败，实际仅 `{'.xlsx'}`。
- 根因：`app/service.py` 调用 `soffice.exe`，未隔离 profile、未检查返回码、未校验产物；GUI 启动器提前返回。
- 已验证修复路径：`soffice.com` + `-env:UserInstallation=file:///...` + `--norestore --nologo --nodefault`，
  手工转换 `EXIT=0` 并产出 45,751 字节 `.ods`。**未改代码，等 Q27 授权。**
- 工作树 22 项（13 M + 9 ??），未提交；清理清单 434 = keep 8 / review 218 / trash 208（约 1.45 GB）。

## 11-25 用户裁决与 P0-4b 执行

- Q27：**批准按 TDD 修 P0-4b**；Q28：**本周给 1 份真实工程 + 1 名复核人**；
  Q29：**本地 Web 编制台，第一用户=造价员**；Q30：**四项口径由用户本人裁决**；
  Q31/Q32：**清理 `out/` + 逐项提交 A 类**；Q33 按 P0-1 冻结执行。
- 新发现根因（第二层）：Python 启动的 soffice 卡在 `VCL ImplGetDefaultWindow`，因为子进程默认写系统
  TEMP/AppData，而当前环境只允许写工作区；只隔离 profile 不够，必须同时收拢
  `TEMP/TMP/HOME/USERPROFILE/APPDATA/LOCALAPPDATA`。
- 已实现：`app/soffice_convert.py`（`find_soffice` / `convert` / `SofficeError`）；`app/service.py` 的
  `pipeline` 与 `audit_export_formats` 改调 `convert`，删除静默跳过。
- 证据：`tests/test_soffice_convert.py` **6 passed**（`out/qa/p0_4b_green3.txt`）；
  两个原失败 API 用例 **2 passed**（`out/qa/p0_4b_api_green.txt`）。
- 全量：`773 passed, 2 skipped, 3 warnings in 1226.88s`，`TESTS=PASS`（`out/qa/p0_4b_full2_20261125.txt`）。
- **P0-4b 完成，测试门禁绿**；P0-2 已完成（fast 20s / core 667s / full 1226s）；
  P0-3 已完成（moved 207 / 434→59 / core 648s PASS / full 1212s PASS）；P0-4 提交边界已定稿。
- **P0 复盘门：通过**（full `775 passed / 2 skipped / TESTS=PASS`；工作树剩余均为 B/C 类并有归属）。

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

## 下一动作（P0 门已过，准备 P1）

1. 等 Q28：本周内的 1 份真实工程 + 1 名造价员复核人；到位后按 P1-1/P1-2 启动。
2. 真实工程未到前，只做 P2 的只读盘点：594 缺码分类、L2 桶闭合（不动引擎计价逻辑）。
3. 真实工程到位后：端到端首跑 → 表-04/08/09/13 回表 → 差异归因 → 用户裁决四项口径。
4. 不新增功能、不扩语料；2024 不出审定件；加密容器不伪造解析。
5. 每轮开始读本卡，结束更新；P1 未复盘不进 P2。

## 阻塞

- **P0 门**：全量 2 项 LibreOffice 导出失败（见上），未通过。
- **修复授权**：Q27 未决，不能改 `app/service.py`。
- 真实工程 + 造价员复核：未提供（Q20）→ L-1/L-2 无法成立。
- 业务口径：舍入位置、2024 出件、下浮范围、价差是否进基数（Q15/Q21 裁决人未定）。
- 产品形态/第一用户：Q22 未定 → P3 无法定范围。
- 数据侧：594 行缺码映射、可 join 换算表、20 本体系标注、2017 带价书。
- 外部能力：GBQ4/6/7、GSH6、sjms 工程文件直读。
- 协作：工作树 22 项未归属；单席写域未落成文件级租约。

## 上次证据

- 全量：`2 failed, 765 passed, 2 skipped in 1132.37s`；失败项见 P0-4 回执。
- 11-25 单测复现：`FAILED tests/test_app_api.py::test_pipeline_creates_xlsx_ods_pdf`，实际 `{'.xlsx'}`；
  证据 `out/qa/probe_ods2_20261125.txt`。
- 11-25 手工修复验证：`soffice.com` + 独立 profile → `EXIT=0`，`out/qa/soffice_probe3/*.ods` 45,751 字节。
- 核心：`33 passed in 14.21s`；OCR：`3 passed in 1.68s`；`--collect-only` 退出 0；`pip check` 无破损。
- P0-6：`out/qa/cleanup_candidates_20261125.tsv`（434 / 8 / 218 / 208）。
- Git：HEAD `2c9d326`；P0-4 `7a35361`；此前 `1b53354` / `32de818` / `5de6100` / `5e21faa` / `434ef1e` / `ce5c993` / `0fa30ee`。
- 11-25 复盘：`.superpowers/memory/2026-11-25-复盘与落地计划.md`；计划 v2：`docs/superpowers/plans/2026-11-25-落地执行计划-v2.md`。
- 11-25 分层：fast `72 passed / 16.92s`；core `754 passed / 662.93s`；full `773 passed / 1226.88s`；清理后 full `775 passed / 1212.13s`。
- 11-25 清理：`CLEANUP=PASS moved=207 skipped=1`；`out/` 顶层 434 → 59；manifest `out/qa/cleanup_manifest_20261125.tsv`。
- 11-25 提交：`854c673` / `7e68017` / `37587dc` / `1f1052e` / `579d13c`。

## 历史（已被取代，仅留档）

- Phase 0：`d79fece` / `2ce6368` / `bbc7c00`；`PHASE0_GATE=PASS`。
- Phase 1：`70794f9`；Phase 2 分段：`9c423d1`。
- 旧卡「HEAD bbc7c00 / 31 项 / .venv 无 pytest / sdd 被忽略」均已被 11-24 Q18/Q24 取代。
- 旧 M3「83/1261、48.2%、unit_mismatch 421」已作废；现行见 `out/qa/recon/metrics.json`。