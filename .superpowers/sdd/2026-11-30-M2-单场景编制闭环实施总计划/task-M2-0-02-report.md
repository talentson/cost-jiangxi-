# M2-0.2 核查报告：M0 发布包 Task 5/6 与工作树归属

- 日期：2026-11-30T20:27:06+08:00
-  Status：DONE_WITH_CONCERNS
- M0：BLOCKED
- 工作目录：`D:/dsh/计价软件`
- 解释器：`D:/dsh/计价软件/.venv/Scripts/python.exe`，Python 3.12.15 / SQLite 3.53.1
- 计划 SHA-256：`53c78da6d660347051f062be197e74ae76607d20561133ecdecfa81de11487d2`（与 brief 一致）
- 证据文件：`D:/dsh/计价软件/out/qa/m2_0_2_m0_status.md`

## 1. 结论

M2-0.2 的只读核查已完成，但 M0 不能判 PASS。

Task 5 的代码和测试源已存在，然而最终绿色证据、正式回执和独立复审缺失；现有名为 `green_contract_pass` 的日志早于最终测试源和构建器，最新 Task 5 日志仍为 `2 failed, 19 passed`。Task 6 仅完成旧包备份，没有新包构建、包内自检、当前合同核验、fast/full、阶段复盘或独立验收。当前 `release/` 仍是 2026-11-19 的旧快照，缺四项当前必需资产和四个 manifest 必需字段。

## 2. 范围与纪律

本轮仅读取计划、接续卡、M0 台账、发布包、构建器、测试源和 Git 状态，并运行三项只读包核验。未执行发布构建、未运行会写验收现场的 `release_selftest.py`、未运行 pytest/full、未修改产品文件、未提交/推送、未派发子代理。只写本报告与指定 QA 证据文件。

## 3. 输入证据

| 输入 | 关键结果 |
|---|---|
| `.superpowers/sdd/progress.md:242-276` | 仅登记 M0 Task 1–4 完成 |
| `.superpowers/sdd/progress.md:284` | 明确写 Task 5/6 与独立发布包验收未完成 |
| `.superpowers/sdd/2026-11-29-M0-发布包收口/progress.md:63-70` | Task 5 已派发但有预检/基线；Task 6 只备份旧包 |
| `docs/superpowers/plans/2026-11-29-M0-发布包收口.md:411-562` | Task 5/6 的验收步骤与门禁 |
| `release/PACKAGE_MANIFEST.json` | 2026-11-19 12:44:46，HEAD `ff86ca4`，dirty，228 个 tools Python 文件 |
| `tools/make_release.py` | 当前合同已含四项资产、v1 冒烟、完整库检查和 manifest 新字段 |

关键文件 SHA-256：

- 当前 `tools/make_release.py`：`14816658eaafc1398cf80f13cf2fbd6f0aa0360468aca049e8f3a9ab74b6db1d`
- 当前 `tools/qa/package_import_gate.py`：`f80f59272670ac5abbcea6cb42cd570349b2006b15dd9b8c7d9a0d37219885aa`
- 当前 `tests/test_release_v1_contract.py`：`76f4a6ad526b1989445cb06b6327d2575da28191c65ca3251920789f2790488c`
- 当前 `release/PACKAGE_MANIFEST.json`：`47edf3f5cecd3ce92f2f48b139a26c37e97089ef88eca48a472eac62392fd667`
- 当前 `release/verify_package.py`：`18012635a8f21f7eac98d12d14812afc2974a7a0c96f634dc865206b95c3dacf`

## 4. Task 5 核查

### 4.1 已存在的实现

- `tools/make_release.py:390-415`：四项资产与完整定额库前置检查。
- `tools/make_release.py:464-532`：真实样本导入、清空、候选、确认、组价的 `v1_api_smoke`。
- `tools/make_release.py:535-626`：真实 quota/fee_result 复算。
- `tools/make_release.py:785-788,1000-1002`：SELFTEST 已接入 v1 与 quota 冒烟。
- `tools/qa/package_import_gate.py:54-59,95-106`：缺资产时在 import 冒烟前失败。
- `tests/test_release_v1_contract.py`：21 个参数化/普通用例，覆盖合同与真实 API 链。

### 4.2 不能判完成的原因

1. 缺计划要求的 `out/qa/m0_release_task5.log`。
2. 缺 `task-5-report.md` 与 Task 5 独立复审记录。
3. 接续卡和 M0 台账没有 Task 5 完成记录。
4. 现有绿色外观日志不可作为当前源证据：
   - `m0_release_task5_green_contract_pass.log` mtime 为 12:07:51；
   - 最终 `tests/test_release_v1_contract.py` mtime 为 12:09:25；
   - 最终 `tools/make_release.py` mtime 为 15:01:40；
   - 该日志没有命令、解释器、basetemp、退出码或 pytest 汇总行。
5. 最新 Task 5 日志 `m0_release_task5_red_visible_checks.log`（12:10:14）明确为 `2 failed, 19 passed, 1 warning in 13.53s`，其后无新的 Task 5 绿色日志。

因此 Task 5 只能登记“实现已进入 HEAD，验收未闭合”，不能登记“完成”。

## 5. Task 6 核查

Task 6 Step 1 的旧包备份存在：

- 备份目录：`D:/dsh/计价软件/out/qa/release_backup_20261129_pre_task6`
- 备份 manifest SHA-256：`47edf3f5cecd3ce92f2f48b139a26c37e97089ef88eca48a472eac62392fd667`
- 与当前 `release/PACKAGE_MANIFEST.json` 完全一致，证明备份的是同一份旧包。

Task 6 其余步骤均无证据：

- 无新包构建日志或 `MAKE_RELEASE=PASS`。
- 无 `release_selftest_m0.log`。
- 无 `verify_package_m0.log`。
- 无 `fast_gate_m0_release.log`、`full_gate_m0_release.log`。
- 无 Task 6 报告、独立复审或阶段复盘。
- 后续 A0 full 记录不能替代 Task 6 的发布包验收。

## 6. 当前发布包核验

### 6.1 旧包自带核验器

命令：

```bash
bash "C:/Users/admin/.qoder-cn/skills/local-windows-exec/scripts/capture.sh" -n 80 -- \
  bash "C:/Users/admin/.qoder-cn/skills/local-windows-exec/scripts/venvpy.sh" "D:/dsh/计价软件" -- \
  -B release/verify_package.py
```

结果：退出 0。

```text
代码与配置 357 条 / 数据底座 9 条 / 合计 366 条
VERIFY_PACKAGE=PASS code=357 data=9
```

该结果只证明旧包两份 SHA 清单自洽，不证明当前 M0 合同。

### 6.2 当前合同核验

将当前 `tools/make_release.py` 的 `VERIFY_PKG` 只读加载并以 `release/verify_package.py` 为 `__file__` 执行，得到退出 1、`VERIFY_PACKAGE=FAIL fail=12`。缺失项：

- `tools/web/v1_workbench.py`
- `tools/model/project.py`
- `out/sjms_quota.sqlite`
- `out/samples/v1_import_sample.xls`
- manifest 字段 `required_assets`
- manifest 字段 `assets`
- manifest 字段 `v1`
- manifest 字段 `quota_db`
- 以及上述字段对应的声明/路径校验失败

### 6.3 当前 import 门禁

命令：

```bash
bash "C:/Users/admin/.qoder-cn/skills/local-windows-exec/scripts/capture.sh" -n 80 -- \
  bash "C:/Users/admin/.qoder-cn/skills/local-windows-exec/scripts/venvpy.sh" "D:/dsh/计价软件" -- \
  -B tools/qa/package_import_gate.py --pkg "D:/dsh/计价软件/release"
```

结果：退出 1，`PKG_IMPORT=FAIL`，同一四项资产缺失。

### 6.4 旧包其他陈旧证据

- manifest 时间为 2026-11-19，HEAD 为 `ff86ca4`，当前 HEAD 为 `981bebe`。
- manifest 顶层缺 `data_asset_count`。
- `release/start_web.bat:14` 仍默认 `D:\工作\audit\.venv\Scripts\python.exe`，不符合 Task 4 解释器回退合同。
- 旧 `release/release_selftest.py` 不含当前 v1 资产/API 门禁。

## 7. 工作树与归属

### 7.1 当前边界

- 分支：`feat/import-pricing`
- HEAD：`981bebef2bf6b84d2d876839e02c439c880e92da`
- `git status --short`：36 个条目（11 modified + 25 untracked entries）
- 暂存区：空
- 已注册 worktree：
  - `D:/dsh/计价软件`，`feat/import-pricing`
  - `C:/Users/admin/.local/share/opencode/worktree/d36393/swift-cabin`，detached `9c423d1`

### 7.2 M0 源码归属不闭合

当前 M0 产品/测试文件在 HEAD 中是干净状态，但 Git 历史显示它们被并入无关主题提交：

- `8d49394`（2026-11-29 15:30，`feat(web): 编制台接入四大模块...`）新增 `tests/test_release_v1_contract.py`，并同时包含多份 M0 测试。
- `bd01518`（2026-11-29 16:46，`fix(data): 0411 同为措施项目...`）包含 `tools/engine/quota_db.py`、`tools/make_release.py`、`tools/qa/package_import_gate.py`、`tools/release/start_web.bat`、`tools/release/diag.bat`。

这与 M0 计划“本轮不提交、一次提交一件事”不一致。当前干净状态不能证明 Task 5/6 已按任务边界收口。

### 7.3 台账与证据未入库

- `.superpowers/sdd/.gitignore` 当前只有 `*`。
- `git ls-files` 不包含 `.superpowers/sdd/2026-11-29-M0-发布包收口/progress.md` 或 Task 1–6 报告。
- 根 `.gitignore` 排除 `out/` 与 `/release/`。
- 因此 M0 任务归属、复审和验收证据目前只存在于本地忽略目录，不符合 AGENTS.md 的接续卡/证据入库要求。

## 8. 精确阻塞清单

M0 进入 PASS 前至少需要：

1. 针对当前测试源和当前构建器重跑 Task 5，保留命令、解释器、basetemp、退出码和正向断言。
2. 生成 `out/qa/m0_release_task5.log` 与 Task 5 正式回执。
3. 完成 Task 5 独立复审并留痕。
4. 执行 Task 6 新包构建，保留备份与 `MAKE_RELEASE=PASS`。
5. 在新包上取得 `RELEASE_SELFTEST=PASS` 且 `skip_NA=0`。
6. 在新包上取得当前合同下的 `VERIFY_PACKAGE=PASS`。
7. 完成 Task 6 fast/full 门禁并保留专属日志。
8. 完成独立发布包验收与 M0 阶段复盘。
9. 建立当前工作树文件级归属/租约清单，并将 M0 台账、报告和验收证据纳入版本控制或明确批准的证据归档位置。

## 9. Concerns

- Task 5 实现存在，但最终绿色证据陈旧且缺正式回执/复审。
- Task 6 实际未执行，当前 release 仍是旧包。
- 旧包自带 verifier 的 PASS 容易误导；当前合同下同一包失败 12 项。
- M0 改动被并入无关提交，且台账目录被 `.superpowers/sdd/.gitignore` 整体忽略，归属不可审计。
- 当前工作树仍有 36 个状态条目，暂存区为空；本轮未触碰这些既有改动。

## 10. 限制与备注

- 未运行发布构建、发布自检或 pytest，避免越过本任务只读边界和两份报告写域。
- 一次辅助性的“Python 启动 bash/gitd 统计状态”探针在 Windows 下启动失败（`3221225794`），未用于结论；状态数量取自直接 `gitd.sh status --short` 输出。
- 本任务未更新 `.superpowers/sdd/progress.md`，因为用户明确只允许写 QA 证据文件和本报告。
