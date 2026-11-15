# AGENTS.md — 计价软件项目开发规范（superpowers）

> 本文件是**硬约束**。用户指令 > 本文件 > 技能默认行为。
> 方法论：superpowers 技能集（brainstorming / writing-plans / executing-plans / test-driven-development /
> verification-before-completion / systematic-debugging / requesting-code-review）。

## 1. 项目目标（用户 2026-11-15 明示的五项能力）

1. 编制清单套定额
2. 做预算与结算
3. 结算审核
4. 打开 sjms 与广联达各类预算/结算/审核文件
5. AI 辅助

产品定义与能力矩阵：`out/产品需求与技术路线_20261115.md`（唯一需求基线，改动须先改它）。

## 2. 开发流程（强制）

任何功能/修复都必须走：

1. **brainstorming**：先问清要什么，产出设计文档（`docs/superpowers/specs/YYYY-MM-DD-*.md`）。
2. **writing-plans**：拆成 2–5 分钟粒度的任务，写 `docs/superpowers/plans/YYYY-MM-DD-*.md`，每任务含
   Files / Interfaces / 失败测试 → 跑红 → 最小实现 → 跑绿 → 提交。
3. **test-driven-development**：先写失败测试；**没有先红的测试就不写实现代码**。
4. **verification-before-completion**：声称"完成/修好/通过"前必须贴命令与输出，不接受"应该可以"。
5. **systematic-debugging**：遇到 bug 先定位根因，禁止试错式改代码。
6. **requesting-code-review**：每个里程碑结束做一次自审（对照计划逐项核对）。

例外：只读查询、数据盘点、一次性诊断脚本不必走完整流程，但结论必须可复现（脚本入库）。

## 3. 代码与数据边界

- **数据侧只读**：`out/gld.sqlite`、`out/信息价/info_price.sqlite` 由数据侧独占写，引擎只 `mode=ro` 打开。
- 新库：`out/sjms_quota.sqlite`（定额/清单/规则/价格/映射），可由 `tools/engine/*.py` 重建。
- 任何"改数据"脚本必须：改前备份 → 改前/改后各打一次关键分布 → 幂等可重跑。
- 加密容器（GBQ4/GBQ6/7、GSH6）**不得伪造解析结果**：拿不到就显式报"不可读 + 原因"。

## 4. 口径红线

- 2013 与 2024 双口径：2024 一律带「待核实」标签，**不出审定件**。
- 下浮系数按**单项合同**登记（R-D6），禁止全局默认；依据未取得前写「依据待核实」。
- 信息价只认 `usable=1`；单位缺失/不在白名单视为无价。
- 报告与界面数字必须能回表（表-04/08/09 → 汇总），恒等式必须闭合。

## 5. 测试与门禁

- 单元测试：`pytest tests -q`（新建 `tests/` 目录，按模块命名 `test_<module>.py`）。
- 引擎自检：`python tools/engine/selftest_*.py`，退出码 0=PASS / 1=FAIL / 2=用法错误。
- 交付门禁：`python release/release_selftest.py`（62 项，含 PDF 出件、诊断包、双清单校验）。
- 提交前：`git status` 干净、测试绿、无 `__pycache__`。

## 6. 目录

```
tools/engine/      引擎与数据管道（import/pricing/fee/audit/report/AI）
tests/             单元与集成测试
docs/superpowers/  specs/ 与 plans/
out/               产物与数据（不入库）
.superpowers/      claims（断言台账）与 progress（接续卡）
```

## 7. 提交规范

`feat|fix|test|docs|chore(模块): 一句话`；一次提交一件事；禁止 `git add -A` 后不检查。
