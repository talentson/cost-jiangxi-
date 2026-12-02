# Task M2-0.4 报告：重跑 A0 外部前置核查

## 1. 状态与结论

- **Status: DONE_WITH_CONCERNS**。本任务的只读核查与证据落盘已完成；父门禁 **A0=BLOCKED**。
- **commits: none**。未提交、未推送、未修改 Git 配置。
- 一句话证据：`unc auth status --format json` 返回 `authenticated=false`；复核人身份/时间/签字方式均未登记；合同七项均无条款位置和确认人；M2 实现对齐复跑 `0/11`；A0 report 探针退出 0 且 `report_verify=true`，但只证明旧证据内部一致，不能放行 A0。
- 依据：`.superpowers/sdd/2026-11-30-M2-单场景编制闭环实施总计划/task-M2-0-04-brief.md`。
- 源计划 SHA-256 实测：`53c78da6d660347051f062be197e74ae76607d20561133ecdecfa81de11487d2`，与 brief 一致。
- 实测时点：`2026-11-30T20:21:58+08:00`。
- 分支/HEAD：`feat/import-pricing` / `981bebef2bf6b84d2d876839e02c439c880e92da`。

## 2. 范围、环境与写域

- 只做只读核查：NAS 认证状态、仓库文档中复核人与合同七项登记、A0 report 探针、M2 对齐探针。
- 未改产品代码、数据库、Git 配置；未登录 NAS、未读取/处理令牌、未执行 NAS 业务命令、未派发子代理、未提交/推送。
- Python：仓库 `.venv/Scripts/python.exe`，经绝对 `venvpy.sh` 调用；探针输出解释器为 Python 3.12.15。
- Git：经绝对 `gitd.sh` 调用。
- 命令回执：经绝对 `capture.sh` 捕获合并 stdout/stderr 与真实退出码。
- 授权写入仅：
  1. `D:/dsh/计价软件/out/qa/m2_0_4_a0_recheck.md`
  2. 本报告

## 3. NAS 认证状态

命令：

```bash
unc auth status --format json
```

退出码 `0`，精确输出：

```json
{
  "success": true,
  "authenticated": false,
  "message": "未登录"
}
```

结论：NAS 未授权，完整资料包无法定位和盘点。本任务未执行登录、未索取令牌、未猜测 NAS 路径、未执行任何 NAS 业务命令。

## 4. 复核人登记核查

复核范围覆盖仓库根目录、`docs/**`、`.superpowers/**` 的 Markdown/文本/JSON/YAML 文档，检索“复核人、复核造价员、初审人、签字方式、可参与时间、角色代号”等登记语。

| 必填项 | 结果 | 证据 |
|---|---|---|
| 造价员姓名或角色代号 | 缺失 | `docs/superpowers/plans/2026-11-30-审核开工前置核查.md:57` |
| 可参与时间 | 缺失 | 同文件 `:58` |
| 签字方式 | 缺失 | 同文件 `:59` |
| 与初审人的独立关系 | 缺失 | 同文件 `:60` |

`docs/superpowers/specs/2026-11-30-工程结算审核工作流-design.md:491` 仍登记为“已确定要指定，姓名/时间未登记”。仓库检索未发现新增的具体身份、时间窗口或签字方式。通用角色定义、D9 异人原则和“待指定”不构成人员登记。

## 5. 合同七项口径核查

| 口径 | 项目登记值 | 条款位置 | 确认人 | 结果 |
|---|---|---|---|---|
| 合同类型 | 未提供 | 缺失 | 缺失 | 缺失 |
| 计价方式 | 未提供 | 缺失 | 缺失 | 缺失 |
| 税口径 | 未提供可认可的合同口径 | 缺失 | 缺失 | 缺失 |
| 下浮 | 未提供 | 缺失 | 缺失 | 缺失 |
| 风险幅度 | 未提供 | 缺失 | 缺失 | 缺失 |
| 调价公式 | 未提供 | 缺失 | 缺失 | 缺失 |
| 争议处理 | 未提供 | 缺失 | 缺失 | 缺失 |

证据：`docs/superpowers/plans/2026-11-30-审核开工前置核查.md:64-78`。

边界：历史文档存在 `0.945` 下浮和 `9%` 税率的算术/源表记录，但明确标注“依据待核实”，且无合同条款定位和确认人（`03-对账样例.md:437,443,473`、`00-概览与方案.md:227`）。旧库 `tax_method/tax_basis/tax_confirmed_by` 同样不构成合同条款证据。故合同七项完整登记为 `0/7`。

## 6. M2 对齐复跑

命令：

```bash
bash C:/Users/admin/.qoder-cn/skills/local-windows-exec/scripts/venvpy.sh D:/dsh/计价软件 -- -B tools/qa/a0_3_precheck_probes.py m2 --root D:/dsh/计价软件
```

退出码 `0`。11 项 checks 全为 `false`，`m2_core_present=false`，`model_files=["__init__.py","project.py"]`。

当前 M2 规格已批准进入计划编制（`docs/superpowers/specs/2026-11-28-单场景编制闭环-design.md:3`），但 Repository、revision、pricing_run、schema v2、source identity、精确数量列和 `boq_subitem.line_no` 均未实现。**M2 计划批准不等于 A0 对齐通过。**

## 7. A0 report 探针复跑

命令：

```bash
bash C:/Users/admin/.qoder-cn/skills/local-windows-exec/scripts/venvpy.sh D:/dsh/计价软件 -- -B tools/qa/a0_3_precheck_probes.py report \
  --precheck D:/dsh/计价软件/docs/superpowers/plans/2026-11-30-审核开工前置核查.md \
  --report D:/dsh/计价软件/.superpowers/sdd/2026-11-30-工程结算审核落地执行计划/task-A0-3-report.md \
  --progress D:/dsh/计价软件/.superpowers/sdd/progress.md \
  --full-summary D:/dsh/计价软件/out/qa/a0_3_fix2_full_gate_summary.json \
  --manifest D:/dsh/计价软件/out/qa/a0_3_local_inventory_manifest.json
```

退出码 `0`。关键结果：

```json
{
  "full": {
    "capture_exit": 0,
    "documents_match": true,
    "passed": 955,
    "skipped": 2,
    "tests_marker": "TESTS=PASS",
    "verify": true
  },
  "inventory": {
    "documents_match": true,
    "manifest_file_count": 47,
    "manifest_src_file_count": 0,
    "manifest_total_bytes": 4067958,
    "verify": true
  },
  "nine_part_missing": [],
  "progress_a0_blocked": true,
  "report_verify": true,
  "required_missing": []
}
```

解释：现有 A0 文档、full summary、manifest 与 progress 内部一致。该探针不检查 NAS 外部状态、不检查人员/合同是否真实登记、不检查当前 HEAD 的实现对齐，也不能替代 A0 签署。

## 8. 现有 full 与本地资料证据边界

- full summary：`955 passed / 2 skipped / capture_exit=0 / TESTS=PASS`，basetemp `out/qa/pytest_full_20261130_145939`。
- 本地 manifest：`47` 文件、`4,067,958` 字节、`src_file_count=0`。
- 上述 full 是 A0-3 修复轮 2 的既有证据；M2-0.4 未重跑 full。full 绿不能解除 NAS、复核人、合同或 M2 对齐阻塞。

## 9. A0 结论与精确用户动作

**A0=BLOCKED，不得进入 A1。**

解除阻塞所需动作：

1. 用户通过正常连接器授权 NAS；不要在对话或文件中提供令牌。授权后由责任方定位并盘点合盛路完整资料包，保存 manifest。
2. 登记复核造价员姓名/角色代号、可参与时间、签字方式，并明确其与初审人的独立关系。
3. 登记合同类型、计价方式、税口径、下浮、风险幅度、调价公式、争议处理；每项带合同条款位置和确认人。
4. 由开发/项目责任方按批准计划完成 M2 Repository、revision、pricing_run、schema v2、写入口 allowlist 对齐，并复跑 m2/schema 探针。
5. 前置齐备后重跑 A0 report 探针与必要门禁，由案例负责人、初审人、独立复核人、合同口径确认人和 A0 放行人实际签署。

## 10. Concerns 与自审

- **Concern**：当前 HEAD 已从 A0-3 证据基线 `2e8d7d7` 前进到 `981bebe`；本任务未重跑 full，旧 full 不代表当前 HEAD 的新测试集。
- **Concern**：A0-3 文档仍保留“M2 规格待批准”的旧表述；当前规格已批准进入计划编制，但实现对齐仍为 `0/11`。report 探针只检查文档一致性，未把该过时状态判红。
- **Concern**：工作树仍有范围外 modified/untracked 改动；本任务未触碰。
- **Concern**：本报告路径被 `.superpowers/sdd/.gitignore:1` 的 `*` 规则忽略；文件已按任务要求落盘，但不会出现在普通 `git status` 中，本任务未修改忽略规则或暂存文件。
- **Concern**：NAS 未登录，完整资料包、复核人和合同七项登记均未补齐，A0 不得放行。
- 自审：brief 四项检查均已执行；NAS 状态、人员/合同登记、report 探针和 A0 结论均有可定位证据；未把 full 绿或 M2 计划批准当作 A0 passage。

## 11. 交付物

- 证据：`D:/dsh/计价软件/out/qa/m2_0_4_a0_recheck.md`
- 本报告：`D:/dsh/计价软件/.superpowers/sdd/2026-11-30-M2-单场景编制闭环实施总计划/task-M2-0-04-report.md`
