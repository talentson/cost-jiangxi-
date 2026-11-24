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

## 8. 开发纪律与项目记忆（2026-11-22 用户明示，所有项目生效）

1. **先问清，再计划，后开工**：需求未 100% 了解时必须提问（可分阶段、从大方向到具体）；
   禁止上来就写代码（闭门造车）。
2. 严格走 superpowers：brainstorming → 设计文档 → 用户批准 → writing-plans → TDD →
   verification-before-completion → code review。设计未批准不得写产品代码。
3. 计划必须**分阶段、可复盘、可更新**；每阶段结束更新计划与进度台账。
4. 开工前完成准备：环境与依赖完整性和兼容性、同类项目代码调研、成熟库优先，不重复造轮子。
5. 反思、堵点、口径裁决与纪律全文见 `.superpowers/memory/2026-11-22-反思与开发纪律.md`。
6. 每轮新会话开始先读该记忆文件与 `.superpowers/sdd/progress.md`，再动手。
7. 2026-11-23 复盘（困难/堵点/差距/计划框架/待裁决 Q11–Q16）见
   `.superpowers/memory/2026-11-23-复盘与落地计划.md`；**每轮结束必须更新 `progress.md` 接续卡**
   （当前阶段 / 下一动作 / 阻塞 / 证据），阶段未复盘不得进入下一阶段。
8. 金额测试夹具必须带来源且同组闭合（A/人工/总价同一次复算），禁止跨组拼对；发现旧夹具可疑时
   先核外部锚再改用例。

## 9. 证据优先与落地门禁（2026-11-24 起，硬约束）

1. **证据先于断言**：任何「完成 / 通过 / 已建 / 已修」必须贴命令与输出，或给出可定位的产物路径。
   记忆里的断言同样要核验；定位不到就写「未证实」，不写「已完成」。
2. **先定解释器，再跑测试**：本仓库 `.venv`(3.12) 与 PATH(3.13) 能力不同，且 `_pylibs2` 会污染
   `onnxruntime`。每条测试证据必须注明「哪个 python、哪条命令、什么 basetemp」。
3. **一条命令门禁**：`scripts/test.ps1`（或等价脚本）未做到退出码 0，不得开新功能；
   不得用长期 `--ignore` 掩盖收集失败。
4. **计划外不改**：无已批准计划/任务单的功能改动不得提交；发现他人改动写回执，不抢改。
5. **接续卡入库**：`.superpowers/sdd/` 不再整体 gitignore；`progress.md` 必须版本化，
   每轮开始读、结束写；阶段未复盘不进下一阶段。
6. **提交边界实时生成**：提交前重跑 `git status` 与 `git diff --stat`；旧清单（HEAD 不同）即作废。
7. **落地定义**：真实工程 + 造价员认可 + 非开发用户独立走完，三者缺一不算落地；
   不得用样本、截图、合成响应替代。
8. **每阶段复盘**：按「目标 / 实际 / 未完成 / 指标前→后 / 证据 / 阻塞 / 是否放行」写，
   并更新计划与 `progress.md`。
9. 本轮实测、堵点、差距与计划见 `.superpowers/memory/2026-11-24-复盘与落地计划.md` 与
   `docs/superpowers/plans/2026-11-24-落地执行计划.md`（草案，待批准）。

