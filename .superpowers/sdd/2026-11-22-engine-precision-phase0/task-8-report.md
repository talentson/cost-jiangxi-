# Task 8 报告：基线报告与缺口台账（2026-11-23）

## 1. 交付物

- 新增 `tools/qa/recon/report.py`：`render(metrics, manifest) -> str` + `main(argv) -> int`。
  - 纯字符串拼装，无模板库；只读产物，不写库、不装依赖。
  - 六节严格齐全：`## 环境` / `## 语料` / `## M1 定额覆盖` / `## M2 2017 覆盖` / `## M3 L1 基线` / `## 缺口与下一步`。
  - 缺失/None/空串数字写「未取到」，真实 0 才写 0（`_num` / `_pct` / `_buckets` 全程 Decimal 算百分比）。
  - `main()` 可选读同目录 `env_check.json`（`--env` 可覆盖）填「环境」节；读不到保持「未取到」，不伪造。
- 新增 `tests/test_recon_report.py`：brief Step 1 原用例 + 1 条增强用例（缺失写「未取到」、缺口每条带责任方、无带价书声明、M3 comparable 占比）。
- 产物 `out/qa/recon/baseline_20261123.md`（按用户 2026-11-23 口径，非 brief 里的 20261122）。

## 2. TDD 证据

- RED：`ModuleNotFoundError: No module named 'tools.qa.recon.report'`，2 failed（见 `task-8-red.txt`）。
- GREEN：`2 passed`（见 `task-8-green.txt`，`--basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t8`）。
- 回归：全部 recon 测试 `62 passed`（见 `task-8-recon-suite.txt`）。
  - 注：`pytest tests -q -k recon` 会收集 `test_ocr_quota_parser.py`，命中设计 §3 已记录的 cp312 `_pylibs2` → onnxruntime DLL 加载失败（与本任务无关）；改用显式 recon 文件列表跑绿。

## 3. 真实流水线

```
PYTHONIOENCODING=utf-8 python tools/qa/recon/env_check.py --json out/qa/recon/env_check.json   → EXIT=0，blocking/warnings 均为空
PYTHONIOENCODING=utf-8 python tools/qa/recon/phase0_gate.py --corpus _tmp/nas_xlsx --out out/qa/recon  → PHASE0_GATE=PASS，EXIT=0
PYTHONIOENCODING=utf-8 python tools/qa/recon/report.py --metrics ... --manifest ... --out out/qa/recon/baseline_20261123.md  → REPORT=OK，EXIT=0
```

- `corpus.tsv` 数据行 **20**（报告语料节逐本列出 book_id / family / profession_block / system_id / priced / exclude_reason）。
- 六个二级标题实测齐全；M3 同时给出 comparable 与 `占 total` 及 not_comparable 五桶。
  **旧基线作废（Task 6 单位修复前）**：原文 `comparable=83` / `6.6%` / ±0.01 命中率 `48.2%` 已被真实跑的新数取代；
  **当前基线**：`comparable=445`（`占 total=35.3%`）、±0.01 命中率 `61.3%`、`diff=172`（详见 §6）。
- M2 如实写 3065 / 2967 / 2961 的**条目解析覆盖**，并显式声明「2017 金额精度未开工（缺带价书）」，不伪造金额精度。

## 4. 自检（verification-before-completion）

- 无编造数字：报告所有数字来自 metrics.json / corpus.tsv / env_check.json；未写任何库。
- 缺源诚实：M2 不把 official_quota_2017 的 parse_ok 当成金额精度；20/20 `system_id=待核实` 如实披露。
- 缺口台账 **10 条**（`baseline_20261123.md` 第 70–79 行；单位修复后新增 `no_qty=37` 一条），
  每条 `[责任方]` ∈ {数据侧, 引擎, 界面, 用户}，且都有下一步动作。
- 未修改 Tasks 1–7 模块（仅新增 report.py）；未 commit（用户选「全部完成再提交」）。

## 5. Concerns

1. **并发写覆盖（已恢复）**：本任务产物 `baseline_20261123.md` 曾被另一写者替换为 5 节编号版
   （`## 1. 复跑` … `## 5. 下一步`）；我按本任务指定的六节口径重跑 CLI 覆盖回，并用 SHA256 与独立探针文件比对确认一致。
   请最终整支评审留意该路径是否被再次改写。
2. **环境文档过期（非阻塞）**：本次实测 `env_check.json` 的 `rapidfuzz`、`multipart` 均已 OK，warnings 为空；
   设计 §3 与 progress 中「缺 rapidfuzz/multipart」的记载已过时，按 AGENTS §4 先实测后改文档的原则，
   此处只记录实测，未擅自改设计文档。
3. `priced` 列在语料中的取值是「带价行数」（如 78/257），不是布尔；报告按原值展示，未做二次解释。

## 6. Regenerate after unit fix（2026-11-23，Task 6 重开修复后）

- Task 6 已修复 M3 单位比较（剥 `100m2/10m3/1000m3` 倍数再比对库内基单位）；管线重跑后
  `metrics.json` 换新数：M3 `comparable 445/1261 = 35.3%`、`hit 273`（61.3%）、`diff 172`、
  `miss 558`、`not_comparable {huan:199, unit_mismatch:22, no_qty:37, no_amount:0, ambiguous:0}`；
  M1/M2 不变。
- **只重跑报告步**（未重跑 gate，按指令；gate 既有证据仍为 `PHASE0_GATE=PASS`）：
  `python tools/qa/recon/report.py --metrics out/qa/recon/metrics.json --manifest out/qa/recon/corpus.tsv --out out/qa/recon/baseline_20261123.md`
  → `REPORT=OK`，EXIT=0。
- `report.py` 最小改动：`_render_m3` 增加可选 `m3.diff_notes`（缺省用模块常量
  `M3_DIFF_SPOT_CHECKS`，仅用户核实过的三条 spot-check），不改 `render(metrics, manifest)` 签名，
  不改 metrics 模块、不手改 `metrics.json`、不写库。
- 实测校验：六节标题数 = 6；`comparable 445；占 total 35.3%` 命中；`unit_mismatch=22` 等五桶齐全；
  缺失值测试仍绿（2 passed）；报告 M3 节含「差异不是同一类」及三条 spot-check 与 DATA/CALIBER/BUG 分类结论。
- 差异抽样（如实引用，不外推）：A4-445 源件基价与库内基价不同 → `DATA`；A10-107 疑似换算/不同子目
  → `CALIBER`；A10-206 分位四舍五入 → 非缺陷。**不把 172 行 diff 一律称为引擎错误。**

## 7. Minor fixes（评审 4 项 Minor，2026-11-23）

1. §3 原文 `comparable=83` / `6.6%` / `48.2%` 标注「旧基线作废」，并指向当前 `445` / `35.3%` / `61.3%`（§6）。
2. §4 缺口台账计数由「9 条」改为「10 条」；实测 `baseline_20261123.md` 第 70–79 行确有 10 条
   （单位修复后新增 `no_qty=37` 一条）。
3. 新增聚焦测试 `test_m3_diff_notes_override_and_builtin_fallback`：传 `diff_notes=["CUSTOM-NOTE"]`
   时只出现 CUSTOM-NOTE、不混入内置 A4-445/A10-107/A10-206；不传时三条内置抽样齐全。
4. `M3_DIFF_SPOT_CHECKS` 的 A10-206 加来源指针 `(兴丰丽园17# 表-01 行 A10-206)`，无其他逻辑改动。

验证：`PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_report.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t8-fix`
→ **3 passed**。报告步重跑 `REPORT=OK`；实测六节标题 6、A10-206 指针命中、缺口行 10 条。
`render(metrics, manifest)` 签名与 metrics 模块未改；未 commit。

## 8. Final review disclosures（整支终审，2026-11-23）

- **Important 1（园林缺失明写）**：`## 语料` 新增
  `- 园林绿化工程：语料池 0 本（采集脚本 NAME_HINT 不含园林），本基线不覆盖；属数据侧缺口。`
  并补审计轨迹行，指向 `out/qa/recon/excluded.tsv`；计数由该文件的实测得出（见 §9），不写死数字。
- **Important 2（清单族样本薄）**：`## M3 L1 基线` 新增
  `- 清单族：2 本、M3 参与行约 11/1261；表-09 列位仅按锚书验证，Phase 1 必须多书校验后再把清单族纳入精度结论。`
  只披露、不改 `_parse_t09`、不声明清单族精度；M3 主体仍为取费表族。
- **Minor（环境标签）**：`## 环境` 的 `pytest basetemp` 改为
  `系统临时目录（不是 pytest --basetemp；本次 basetemp 见命令）`；`tempfile.gettempdir()` 未被误标。
- 验证：仅重跑报告步 → `REPORT=OK` EXIT=0；`PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_report.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t8-fix2`
  → **3 passed**。实测六节标题 6、语料 20 本、园林行/清单族行/审计轨迹行齐全、
  M3 `445 / 273 / 172 / 558` 未变、缺口行 10 条。未改 metrics 模块与 `render()` 签名；未 commit。

## 9. Excluded counts derived（诚实性修复，2026-11-23）

- 删除 §8 中两个 superseded 计数并列的表述：`report.py` 不再硬编码任何排除计数。
- 新增 `read_excluded_stats(path)`：读 `excluded.tsv`（Tab 分隔、UTF-8-sig、跳表头/空行），
  按 `exclude_reason` 实测 `total` / `superseded` / `by_reason`；`main()` 默认从 manifest 同目录取该文件
  （`--excluded` 可覆盖），读不到则渲染「未取到」，不伪造。
- `render(metrics, manifest, excluded=None)` 仅新增**可选**第三参；原有两参调用保持不变，
  metrics 模块未改。语料节审计行的行数与 superseded 数在运行时从 `excluded.tsv` 填入
  （本次真实产物见 `baseline_20261123.md` 语料节）。
- 新增聚焦测试 `test_excluded_counts_are_derived_from_tsv`：2 条 superseded + 1 条 priced=0 的小文件，
  断言 `total=3`、`superseded=2`，且渲染出 `superseded 2` 与 `3 行`。
- 验证：仅重跑报告步 → `REPORT=OK` EXIT=0；`PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_report.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t8-fix3`
  → **4 passed**。`report.py` 中已无任何固定排除计数常量；未 commit。

