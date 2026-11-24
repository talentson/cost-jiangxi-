# SDD progress（接续卡）

更新时间：2026-11-24 12:58
HEAD：以 `git log -1` 为准（本卡证据基线 `ce5c993`）
规则：每轮开始读本文件；每轮结束更新「当前阶段 / 下一动作 / 阻塞 / 证据」；阶段未复盘不进下一阶段。
本文件目前仍被 `.gitignore` 忽略（待 Q24 批准后入库）。

## 当前阶段

- 设计：Phase 0–1 已批准（2026-11-23，Q16）；**Phase 2+ 待批准**。
- Phase 0：完成（`PHASE0_GATE=PASS`，20 本语料，M1/M3 基线）。
- Phase 1：完成（`phase1_report.md`：644 行、445 可比、273 HIT、172 非 HIT、BUG 0）。
- P2：**未开工**。换算仍 `BLOCKED=CONV_SOURCE`（`std_conv` 自增序、`conv_norm_link` 全 `linked='N'`）。
- 11-24 06:58–08:39 有 5 个计划外提交（suggest / 缺口清单 / 异版参照），
  `docs/superpowers/plans/` 无对应计划，本卡此前未记录；已在本轮复盘登记，等待用户定性。

## 本轮实测（2026-11-24）

- 工作树：31 项未归属（17 M + 14 ??）；`提交边界清单_20261123.md` 写 HEAD `c0b6188`，已过期。
- `.venv`（3.12.15）**无 pytest**；PATH `python`（3.13.7）有依赖。
- `python -m pytest tests` **收集失败**：`tests/test_ocr_quota_parser.py` →
  `_pylibs2\onnxruntime` DLL load failed（cp312 二进制在 cp313 下加载）。
- 加 `--ignore=tests/test_ocr_quota_parser.py` 后约 10 分钟仅到 9%，停在 `test_app_api` 段，已中止。
- 核心 6 个测试文件（unit_factor / A_rounding / recon_phase0_gate / export_caliber_labeling /
  caliber_pair_scan / env_setup）**33 个测试点全过**（33 dots，无 F/E）。
- 仓库无 `requirements*.txt`；`pyproject.toml` 无 `[project.dependencies]`。
- `.superpowers/sdd/` 仍被 `.gitignore:34` 忽略。

## P0-1 / P0-2（2026-11-24 12:15 完成）

- 冻结说明：`out/qa/freeze_20261124.md`（F1–F10 禁止项；A1–A7 允许项；解冻条件）。
- 提交边界：`out/qa/commit_plan_20261124.md`（HEAD `62ef22e`；34 项 = A 11 / B 18 / C 4 / D 1）。
- 本轮未 `git add` / `git commit`；HEAD 未变；暂存区为空；`out/qa` 被忽略，两个文件不入库。
- 待用户逐项批准 A 类；B/C/D 不动。

## P0-2 执行回执（2026-11-24 12:55）

- A 类 11 项已按批次 1–4 提交：
  `1b53354` docs(recon) / `32de818` docs(memory) / `5de6100` docs / `5e21faa` feat(qa)。
- Q24：`434ef1e` docs(sdd)，79 个文件（78 个 sdd + `.gitignore` 仅 sdd 规则）；
  `progress.md` 已入库；`.gitignore` 仍有 B1 其他改动未提交。
- Q18：`ce5c993` build(env)，重建 `.venv`（Python 3.12.15）+ `requirements.txt` / `requirements-dev.txt` /
  `requirements.lock`（49 行）。证据：`--collect-only` 退出 0；核心 6 文件 **33 passed in 14.21s**；
  `tests/test_ocr_quota_parser.py` **2 passed**（3.13 下的 `_pylibs2` DLL 收集失败消失）。
- 剩余工作树 **23 项 = B 18 / C 4 / D 1**；B/C/D 未动。旧 `.venv` 已改名 `.venv_bak_20261124`，未删。

## 下一动作（P0 继续，不擅自扩面）

1. P0-4：`_pylibs2` 改为 cp 标签感知的后备注入（优先 site-packages），补失败测试；
   新增 `scripts/test.ps1`（UTF-8、项目内 basetemp、一条命令跑全量）。
2. P0-6：生成 `out/qa/cleanup_candidates_20261124.tsv`，只移 `out/_trash`，不直删。
3. P0 复盘门：贴 `git status`、`test.ps1`、`--collect-only`、`progress.md` diff；过了再进 P1。
4. P1 仍需用户给真实工程 + 造价员；拿不到就停，不用样本替代。

## 阻塞

- 真实工程 + 造价员复核：未提供（Q20）→ L-1/L-2 无法成立。
- 业务口径：舍入位置、2024 出件、下浮范围、价差是否进基数（Q15/Q21 裁决人未定）。
- 数据侧：594 行缺码映射、可 join 换算表、20 本体系标注、2017 带价书。
- 外部能力：GBQ4/6/7、GSH6、sjms 工程文件直读（加密/格式未知）。
- 环境：canonical 解释器未定；依赖清单缺失；全量测试不可一键。
- 协作：31 项工作树改动无归属；单席写域尚未落成文件级租约。
- 提交授权：未批（当前只出清单）。

## 上次证据

- 复盘：`.superpowers/memory/2026-11-24-复盘与落地计划.md`（16 条实测事实 + 更正表）。
- 计划：`docs/superpowers/plans/2026-11-24-落地执行计划.md`（草案，P0–P4，Q18–Q26）。
- 精度：`out/qa/recon/metrics.json`（M1 667/1261；M3 445 可比 / 273 hit / 172 diff / 594 miss）；
  `out/qa/recon/phase1_report.md`（L2 可判 0/20；BUG 0；瓶颈=缺码与抽取）。
- 测试：核心 6 文件 33 dots 全过；全量收集失败（`_pylibs2`）；`--ignore` 后 10 分钟 9% 已中止。
- Git：`62ef22e` HEAD；`git status --short` 31 项；`git log` 11-24 5 个计划外提交。

## 历史（已被取代，仅留档）

- Phase 0：`d79fece` / `2ce6368` / `bbc7c00`；`PHASE0_GATE=PASS`。
- Phase 1：`70794f9`；Phase 2 分段：`9c423d1`。
- 旧卡「P2T1 未提交 / HEAD bbc7c00 / 提交边界清单 HEAD c0b6188」均已被 11-24 提交取代。
- 旧 M3「83/1261、48.2%、unit_mismatch 421」已作废；现行见 `metrics.json`。
