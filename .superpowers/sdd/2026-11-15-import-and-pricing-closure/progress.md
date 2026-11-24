# SDD ledger — plan: docs/superpowers/plans/2026-11-15-import-and-pricing-closure.md

Pre-flight: Task 1 产出 Project/Unit/Section/BillItem/QuotaItem 由 Task 2/3/4/6 消费，签名一致（dataclass 字段名与计划 Interfaces 相同）；无冲突。

## Task 1: 工程模型四层
- RED: `pytest tests/test_model_project.py` → `ModuleNotFoundError: No module named 'tools.model.project'`
- GREEN: `pytest tests/test_model_project.py` → 2 passed
- Commit: 19a8ccd `feat(model): 工程模型四层 dataclass（Project/Unit/Section/BillItem/QuotaItem）`

Task 1: complete (commits 19a8ccd, tests: pytest tests/test_model_project.py → 2 passed)

## Task 2: 表-08 导入器
- RED: `pytest tests/test_import_gccp_xlsx.py` → `ModuleNotFoundError: No module named 'tools.import_'`
- RED(2): 首版实现后合计不符 —— `8895010.03 vs 9083195.18（差 188185.15）`
- Ruling: 清单编码不止 9/12 位数字，还含补充清单 `04B001..04B004`（合计 188,185.15，恰好等于差额）；编码判定放宽为 `\d{9}|\d{12}|\d{2}[A-Z]\d{3}`，测试断言同步 — 若错则少计 188k，且所有含补充清单的工程都会漏行
- GREEN: `pytest tests/test_import_gccp_xlsx.py` → 3 passed（合计与表-04 精确一致 9,083,195.18）
- Commit: fb8f212 `feat(import): 表-08 导入器（清单行/分部行/补充清单编码/单位原样）`

Task 2: complete (commits fb8f212, tests: pytest tests/test_import_gccp_xlsx.py → 3 passed)

## 待办
- Task 3 计价引擎（2004 基价法 + 恒等式）
- Task 4 清单→定额匹配（70 条金样本）
- Task 5 NAS 计价书批量配对
- Task 6 CLI import/price

## Task 3: 2004 基价法计价
- RED: `pytest tests/test_pricing.py` → `ModuleNotFoundError: No module named 'tools.engine.pricing'`
- RED(2): 首版实现恒等式差 0.01（K 用未舍入基数算、各分项却已舍入）
- Ruling: 取费前先把人材机定到分，再逐项取费、K = 各舍入分项之和（会计口径）— 若错则每单 1 分钱缺口、批量后报表合计对不上
- GREEN: `pytest tests` → 8 passed（含模型/导入/计价）
- Commit: 见 git log `feat(engine): 2004 基价法计价（分项舍入 + 恒等式闭合）`

Task 3: complete (tests: pytest tests → 8 passed)

## Task 4: 清单→定额匹配（并发会话交付，Lead 复测）
- 交付：`tools/engine/quota_match.py` + `eval_match.py` + `tests/test_quota_match.py`
- 基线（70 条金样本全量）：Top1 25/70=35.7%，Top3 34/70=48.6%
- 改进：名称相似度改「召回优先」（定额名常为清单名超集）+ 特征/单位加权
- 改进后：Top1 26/70=37.1%，Top3 40/70=57.1%；`pytest tests/test_quota_match.py` → 1 passed
- Commit: 4e9bf8c
- 结论：**未达计划目标（Top1≥60%/Top3≥85%）**，金样本仅 70 条是主要瓶颈；下一步：NAS 扩样本 + LLM 重排
