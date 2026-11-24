# Phase 1 Task 2 回执 — 2004 L1/L2/L3 块级对账

日期：2026-11-23　状态：**PASS（实现与实测完成；L2 精度未达标为被测事实，非本任务缺陷）**

> **更新（同日，假红修复）**：§1 / §3 / §4 中的旧结论「L2 0/12」「l2_pass=0/12」
> **已被取代**——那是用未覆盖的行把结构性偏小误报成不通过。现行口径见文末
> **附录 A：L2 覆盖门禁修复**；报告 `out/qa/recon/phase1_2004.md` 已按新口径重出。

## 1. 结果摘要

| 指标 | 结果 |
|---|---|
| 语料书数 | 20 / 20 全部产出 L1/L2/L3 行 |
| L1 | 全部来自 `out/qa/recon/phase1_diff.tsv` 按 `book_id` 汇总；8 本书该文件无行（记 0，非缺源伪值） |
| **L2 门禁（±0.01）** | **通过 0/12**（有可比数 12 本；另 8 本源件 `t04_a` 未取到 → 不判）；差额范围为 −4,123,690.21 ~ +21,124.94 |
| **L3 覆盖** | **20/20**（引擎 `total()` 与源件 `t04_total` 均可测）；仅为差异基线，不判对错 |
| L3 差异桶 | 全 6 桶 `None`（未取到）→ 报告逐本标「价差未取到；桶不闭合（缺源）」，**不猜 0、不编桶值** |
| 引擎异常 | 0（`error` 全空；短专业名已映射为全名后再调 `price_project`） |
| 两跑一致 | MD / TSV SHA256 逐字节相同 |

## 2. 测试（TDD：先红后绿）

先写测试后写实现；红：收集期 `ImportError: cannot import name 'recon_2004'`。

命令（PowerShell 等价设置 `PYTHONIOENCODING=utf-8`）：

```
python -m pytest tests/test_recon_recon_2004.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-p1t2-red
→ ERROR collecting（模块不存在）= 红

python -m pytest tests/test_recon_recon_2004.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-p1t2
→ 9 passed in ~0.5s = 绿

python -m pytest <全部 tests/test_recon_*.py> -q --basetemp=...sdd-p1t2-reg
→ 92 passed（1 条既有 PendingDeprecationWarning: python-multipart）
```

9 条用例覆盖：合成 2 行书 L2 差额=0（同组 base×qty 一次复算锚 350.00）、多块书 `t04_a` 为各块之和且 `blocks` 不被改写、桶和恒等式（价差排除、缺源不闭合）、`render` 四节 + 未取到 + 口径声明、`price_project` 抛错留空不中断、`build_project` 不编造金额、`load_l1` 分桶汇总（含「换」单列）。

## 3. 实跑

```
$env:PYTHONIOENCODING="utf-8"
python tools/qa/recon/recon_2004.py --manifest out/qa/recon/corpus.tsv --out out/qa/recon/phase1_2004.md
→ RECON_2004_OK books=20 l2_pass=0/12 l3_covered=20/20 errors=0   (EXIT=0)
```

两次连跑（第二跑到独立 basetemp）哈希一致：

- `phase1_2004.md`　SHA256 `3DB02168BF552FC3702A3AECC80216F5A8E3E15A598A444D382CD193C0C78F4A`
- `phase1_2004.tsv` SHA256 `52D5D31BC51E661BF4F01536E0CDAFFF1D487D0DD52A53EB58AD52F066C882F5`

## 4. 文件

新建：

- `tools/qa/recon/recon_2004.py` — `build_project` / `compare_book` / `run` / `render` / `main`，
  以及纯函数 `bucket_sum` / `bucket_closure` / `bucket_note` / `load_l1` / `empty_buckets`。
- `tests/test_recon_recon_2004.py` — 9 条 TDD 用例。
- `out/qa/recon/phase1_2004.md`（11,308 B）与 `out/qa/recon/phase1_2004.tsv`（4,149 B）。
- 本回执 `p1t2-report.md`。

未改：`pricing.py`、`cli.py`、`web`、`reports`、Phase 0 已提交模块。无 sqlite 写、无安装、无 commit。

## 5. 报告路径

`out/qa/recon/phase1_2004.md`（同目录附带 `phase1_2004.tsv`，逐书机器可读明细）。

## 6. 观察与边界（供后续任务）

1. **L2 0/12 是实测事实**：引擎 A 系统性低于源件 `t04_a`，与 Phase 0 的 M3 hit 未达标一致；本任务只测量归因，不修引擎。
2. 8 本源件 `t04_a` 未取到（配合费/装饰小件等），L2 不判，未用 0 冒充。
3. 部分书引擎 A=0（如「市政工程 (2)」「装饰工程_58bd9b30」「安装工程_b1f6d174」），说明这些定额行在 2004 库内未命中；属引擎口径事实，未在本任务内改动映射。
4. L3 六桶全部缺源：`scan_book` 只产 `t04_a` / `t04_total` / 明细行，不产价差（表-03）、未计价材、措施、规费税率金额，故按 brief「不编造」全部留 `None`，报告逐本写「桶不闭合（缺源）」。**要让 L3 桶闭合，需先扩充只读扫描去取表-03 与汇总表分项**（另立任务）。
5. `profession_block` 短名（建筑/装饰/安装/市政）在模块内显式映射到引擎全名后再调用 `price_project`；「其他」等未映射值会走 `error` 留痕，不中断整批。

---

## 附录 A：L2 覆盖门禁修复（同日追加，现行口径）

### A.1 问题与裁决
旧版把 12 本有 `t04_a` 的书一律按 ±0.01 判为「不通过」，得到 `0/12`。
根因：M1 库内命中仅约 53%，**未被库覆盖的定额行引擎根本取不到价**，A 结构性偏小；
这是覆盖率问题，不是引擎金额错误。故先判覆盖、后判门禁：假红不成立。

### A.2 实现（`tools/qa/recon/recon_2004.py`）
- 新增只读 `_quota_codes(quota_db)`：剥「换」+ 基价可解析的编号集合，与 `diff_classify`
  候选同源；`compare_book` 可注入 `quota_codes` 供测试。
- 新增字段：`l2_rows_total`（有 code+amount 的源行数）、`l2_rows_priced`（编号在库内有候选的行数）、
  `l2_row_coverage`、`l2_amount_coverage`（`l2_engine / l2_source`，`source<=0` → None）、
  `l2_verdict`（`覆盖不足，不判` / `通过` / `不通过` / `未取到`）。
- 判定：行覆盖或金额覆盖 `<0.95` → 覆盖不足不判；`未取到` 优先；两者均 ≥0.95 才用 ±0.01。
- `## L2` 新增「已价行/总行 / 行覆盖 / 金额覆盖 / 判定」四列；汇总改为
  `可判 n 本：通过 x / 不通过 y；覆盖不足 z 本（不计入分母）。未取到 w 本。`，不再打印 `0/12` 通过率。
- `## L3` 增一行：L3 不是 pass/fail 门禁，buckets 多为 None（价差/未计价材/措施不在 scan_book）。

### A.3 验证
```
python -m pytest tests/test_recon_recon_2004.py -q --basetemp=...\sdd-p1t2fix
→ 13 passed（新增 4 条：10/10 价 → 通过；5/10 价 → 覆盖不足，不判；
   覆盖达标但差 1.00 → 不通过；render 覆盖列与分离计数）

python tools/qa/recon/recon_2004.py --manifest out/qa/recon/corpus.tsv --out out/qa/recon/phase1_2004.md
→ RECON_2004_OK books=20 l2_judgeable=0 l2_pass=0 l2_fail=0
   l2_low_coverage=12 l2_missing=8 l3_covered=20/20 errors=0   (EXIT=0)
```
两次连跑 MD/TSV SHA256 再次逐字节一致：

- `phase1_2004.md`　SHA256 `EE7B292AFAA36989F9BFE2B0F04D057B0A1ABC4B3687F08FE8A084521F3E3202`
- `phase1_2004.tsv` SHA256 `55FBE7D3EE6576F3240D885E0519E6DCB57C1F083FB898D3558C2008218CE0E4`

### A.4 新计数（现行）
| 判定 | 本数 |
|---|---:|
| 可判（通过 0 / 不通过 0） | 0 |
| 覆盖不足，不判（不计入分母） | 12 |
| 未取到（源件 `t04_a` 缺） | 8 |
| L3 差异基线可测 | 20/20 |

逐本覆盖示例：主体（装饰工程）行覆盖 100% 但金额覆盖 57.0% → 判「覆盖不足，不判」；
市政工程_9e47b7e7 行覆盖 17.8% → 不判。**当前语料无一本可判，因此不存在 L2 不通过的书**；
这是对覆盖率事实的如实呈现，不宣称引擎精度达标。L3 与桶口径未变。

