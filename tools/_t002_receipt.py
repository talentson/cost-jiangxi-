# -*- coding: utf-8 -*-
"""写 T-20261118-002 回执（UTF-8 无 BOM）。只写回执，不改任何代码/测试/文档/sqlite。"""
import io
import os

OUT = r"D:\dsh\AI-Agent协同组\调度\outbox\jijianyinqing\T-20261118-002-回执.md"
os.makedirs(os.path.dirname(OUT), exist_ok=True)

TXT = """# T-20261118-002 收口核对回执

- 任务：T-20261118-002（收口核对单，只核对不重做）
- 执行：计价引擎（jijianyinqing）
- 时间：2026-11-19
- 工作区：D:\\dsh\\计价软件（分支 feat/import-pricing，只读核对）
- 边界遵守：未改任何代码/测试/文档，未写任何 sqlite，未重跑组价，未解密，未补装数据

## 一、逐项对照表

| # | 核对项 | 结论 | 证据（命令或 file:line + 关键输出） |
|---|---|---|---|
| 1 | `price_std17_project` status 一律「待核实」，成功也不标「可用」 | **PASS** | `tools/engine/pricing.py:442` 定义；`:455` `PriceResult(..., status="待核实", ...)`；`:500`（函数末）`result.status = "待核实"`，注释「OCR 试算不得晋级为「可用」」；docstring `:451` 「status 一律「待核实」，成功时也不得标成「可用」」。测试：`python -m pytest tests\\test_pricing_std17.py -q` → `2 passed`；断言 `test_pricing_std17.py:25` `assert res.status == "待核实"`、`:31` 同上（缺项时）。 |
| 2 | `composed_fee_2017` 文案写明「std17_item_v2 的 OCR 条目，一律待核实，不得当官方统一基价或审定」 | **PASS** | `tools/cli.py:978` 定义 `def composed_fee_2017(...)`；其 docstring 原文含「数据源是 std17_item_v2 的 OCR 条目，结果一律待核实，不得当作官方统一基价或审定。」测试：`python -m pytest tests\\test_cli_fee_2017.py -q` → `5 passed`（含 `test_fee_2017_emits_total_with_identity` 等）。 |
| 3 | `docs/superpowers/plans/2017-official-ingest-schema.md` 覆盖 字段／来源标记／待核实与已核对状态／与 norm_item 关联，且只设计未装数 | **PASS（含 1 处表述差异，见注）** | 文件 93 行。字段：§2 三张表逐列列出（`official_source_2017` / `official_quota_2017` / `official_consumption_2017`）。来源标记：`:26-31` `book_title/src_pdf/sha256/page_count/ocr_txt/ocr_jsonl/ocr_engine/ocr_run_at`。待核实：`:5`、`:17`、`:33`、`:47`、`:61`、`:73` 全部要求 `status='待核实'`。与 norm_item 关联：`:49` 唯一约束 `(book_key, code)`、「对照只读 `norm_item`，不写回 `gld.sqlite`」，`:63-65` 设 `official_norm_match_2017` 只存对照。未装数：`:4` 「只在 `out/gld_derived.sqlite` 建表和试装数」、`:85-87` 「只打开原书渲染核对版面，没有把页上的数字写入数据库」。 |
| 4 | 库位一致性：std17_* 四表都在 `sjms_quota.sqlite`（item_v2 2,259 行），`gld.sqlite` 内 std17_* 为 0；两条线有无混写 | **PASS（无混写）** | 实测（`mode=ro` 直查）：`out\\sjms_quota.sqlite` → `std17_item 1,551`／`std17_item_v2 2,259`／`std17_mech 460`／`std17_quota 973`；`out\\gld.sqlite` → std17_* **0 张**。混写扫描：4344 个 .py/.md 中「同一行同时含 `gld_derived` 与 `std17_`」**0 条**；±2 行邻近混提 **0 条**。两线分明：官方基价 → `gld_derived`（方案 `:4/:72/:79`，`tools/import_/official_2017_ingest.py:2,:22 FORBIDDEN_DB_NAMES={'gld.sqlite'},:94-96 raise`）；OCR 试算 → `std17_*`（`pricing.py:32 DB = out/sjms_quota.sqlite`、`:458` 只读打开）。 |
| 5 | 历史计划 `2026-11-15-import-and-pricing-closure.md` 第 117／122 行仍写 Top1/Top3 | **PASS（残留存在，建议补横幅）** | `2026-11-15-…closure.md:117` 「`eval_match.py` 输出 `Top1/Top3` 命中率 CSV」；`:122` 「跑绿，并跑 `eval_match.py` 记录 Top1/Top3」。对照 `2026-11-17-pricing-systems-closure.md:22` 「Task 4 清单→定额 Top1／Top3 匹配率｜**口径已废除**｜从本计划移除。匹配率不是产品门槛」；同文件 `:36`、`:422`、`:438` 均重申无 Top1/Top3 门槛。 |

### 注（第 3 项表述差异，不改文件）

方案文档用「`status='待核实'` + 对照三态（已对照／缺编号／名称不一致）」表达状态，**没有单独一个「已核对」状态字段**；语义上「已对照」等价于「已核对」。若要求字面出现「已核对」字段，属文档措辞补强，非缺项。

## 二、测试命令与输出（只跑测试，未改测试）

```
$ python -m pytest tests\test_pricing_std17.py tests\test_cli_fee_2017.py \
    tests\test_official_2017_ingest.py tests\test_official_2017_parse.py \
    tests\test_std17_unit_factor.py -q
.......................                                                  [100%]
（23 passed）

$ python -m pytest tests\test_pricing_std17.py -v
tests\test_pricing_std17.py ..                                           [100%]
============================== 2 passed in 0.04s ==============================
```

## 三、第 5 项建议（只报不改）

**建议在 `2026-11-15-import-and-pricing-closure.md` 顶部加一行**：
「> 本计划已被 `2026-11-17-pricing-systems-closure.md` 取代；其中 Task 4「清单→定额 Top1/Top3 匹配率」口径已废除（后者第 22 行），匹配率不是产品门槛。」

理由：11-15 计划第 117／122 行仍把 `eval_match.py` 的 Top1/Top3 当验收动作，读者若只读该文件会把已废口径当成现行标准。按单要求**未改动该文件**。

## 四、三行摘要

1. **做了什么**：按核对单五项逐项只读核对（代码两处、方案文档一处、两库实测、两版计划残留对照），未重做、未改任何文件、未写库。
2. **证据**：`pricing.py:442/455/500`、`cli.py:978` 文案原文、方案文档 93 行逐项覆盖、`sjms_quota.sqlite` 四表 1551/2259/460/973 与 `gld.sqlite` std17_* 0 表、混写扫描 0 条、pytest 23 passed。
3. **未完成项**：无 FAIL；仅 1 条建议（11-15 计划加「已被取代」横幅）与 1 条措辞差异（方案文档无字面「已核对」字段，用「已对照」表达），均按要求只报不改。
"""

with io.open(OUT, "w", encoding="utf-8", newline="\n") as fh:
    fh.write(TXT)
print("回执已写：", OUT, os.path.getsize(OUT), "字节")
print("前 3 字节：", open(OUT, "rb").read(3))
