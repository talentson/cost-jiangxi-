# -*- coding: utf-8 -*-
"""改 05：①§0 表 conv_coverage 行（实测不存在）②§0.1 元数据读法实测订正 ③§8 变更纪律（写者+新规矩）"""
import os, shutil

ROOT = r"D:\dsh\计价软件"
p = os.path.join(ROOT, "05-数据底座与三库关系.md")
bak = p + ".bak_1108a"
if not os.path.exists(bak):
    shutil.copy2(p, bak)
d = open(p, encoding="utf-8").read()
n0 = len(d)

# ① §0 表 conv_coverage 行
old = ("| `gld.sqlite.conv_coverage` | **改名 `conv_coverage_invalid`，不得引用**（原报 6,283/86,185=7.29% 是编号巧合） "
       "| 同上；恒等检验见 `jx_v2.conv_link_audit`（verdict=invalid） |")
new = ("| `gld.sqlite.conv_coverage` | **该表在库内从未存在（2026-11-08 实测：`sqlite_master` 命中 0）**，库内只有 "
       "`conv_coverage_invalid`（20 行，已作废）；登记簿 `table_registry` 原把它写成「唯一事实源」，是指向空表的死链，"
       "该行已删除、说明并入 `conv_coverage_invalid` | 同上；恒等检验见 `jx_v2.conv_link_audit`（verdict=invalid）；"
       "`tools\\audit_gld_tables_and_ownership.py` |")
assert old in d, "① 锚点未命中"
d = d.replace(old, new)

# ② §0.1 整块
i1 = d.find("### 0.1 工程级口径元数据的读法")
i2 = d.find("## 1. 三库现状")
assert 0 < i1 < i2, (i1, i2)
new01 = """### 0.1 工程级口径元数据的读法（2026-11-08 实测订正，Chief 裁定）

**判口径只认工程级元数据，清单轴与定额轴分开取**（85/85 真实样本可读；复现 `python tools\\scan_classificationid_all.py`）：

| 轴 | `.GBQ4`（80/80 明文） | `.GBQ6`（5/5） |
|---|---|---|
| **清单规范** | ZIP **归档注释** `[General] BQAccordingAs` = `工程量清单项目计量规范(2013-江西)`，**80/80** | `GSPFiles/Config.ini **[BidTemplate]** ClassificationID` = `江西13清单规范XML3.3标准`，**5/5**（每文件 1 条） |
| **定额** | ZIP **归档注释** `[General] AccordingAs`：建装 2004 **50**、市政 2006 **23**、市政 2017 **4**、房建 2017 **3**（合 80） | **只有序列代号** `JiangXi2017`；具体哪本定额册明文层找不到 → **待核实**（疑在加密 `GSPFiles/Bid.GSP`） |
| 金额 / 税 | 注释 `[General] ProjectAmount` / `TaxMethod`（文字：增值税、一般计税法） | `Overview.ini [General] ProjectAmount` / `TaxMethod`（数字 `1`）/ `TaxAdjust` / `TaxAdjustID` |

⚠️ **`ClassificationID` 不是清单标准字段，只是模板线索**。实测它在**三个不同 INI 节**里装**三类东西**：

| 容器 | 条目 | 节 | 取值 | 条数 | 是什么 / 归轴 |
|---|---|---|---|---|---|
| `.GBQ4` | `Config/GBQ/Config.ini`（130 B） | `[JobTemplate]` | `JiangXi2004` | **73** | 工程模板 / 定额序列代号 → 定额轴（仅序列级） |
| `.GBQ4` | `Config/GBQ/Config.ini` | `[JobTemplate]` | `JiangXi2017` | **7** | 同上 |
| `.GBQ6` | `GSPFiles/Config.ini` | `[BidTemplate]` | `江西13清单规范XML3.3标准` | **5** | 清单规范 / 标书模板 → 清单轴 |
| `.GBQ6` | `GSPFiles/Config.ini` | `[<N>]` | `JiangXi2017` | **49** | 单位工程的定额序列代号 → 定额轴（仅序列级） |

- `[<N>]` 与 `GSPFiles/GBQ_N.GSP` **一一对应**（医院清单内样本 14 节 ↔ 14 个 `GBQ_N.GSP`）；`[BidTemplate]` 与 `[<N>]` 并存是**设计如此，不是冲突**。
- 旁证：`[<N>].ClassificationID = JiangXi2017` 与 GBQ7 对象流的 `NormDBSerialID=JiangXi2017` **同值** → 确认是**定额库序列**，不是清单规范。
- **硬规则**：① `ClassificationID` 只当模板线索，判清单口径看 `BQAccordingAs`（GBQ4）或 `[BidTemplate]`（GBQ6）；
  ② GBQ6 只有序列代号，**判不出具体册号 → 标「待核实」**，不得用序列代号冒充册号；
  ③ 两层级分开读、分别归轴，**禁止互相覆盖**（两值不同不是「冲突」，是不同字段）；
  ④ 留痕记 `source_entry` / `source_layer` / `source_value`。
- 完整实测见 `01-广联达数据格式.md` §25。

"""
d = d[:i1] + new01 + d[i2:]

# ③ §8 变更纪律
old8 = "1. 三库定位调整须 Chief 裁决并在本文件登记；本文件由计价引擎独写，他人只读。"
new8 = ("1. 三库定位调整须 Chief 裁决并在本文件登记；本文件由 **计价数据** 维护（2026-11-07 归口，见文件头），"
        "引擎与他人只读；§1–§10 引擎原稿的改动处标日期与理由。")
assert old8 in d, "③-1 锚点未命中"
d = d.replace(old8, new8)

old8b = "4. 与 `01-广联达数据格式.md`（计价数据独写）冲突时，以「条数来源」标注裁决：索引条数取 `gld.sqlite`，容器格式以 01 为准。"
new8b = old8b + """
5. **`out\\gld.sqlite` 只放 `tools\\extract_gld.py` / `multistandard_tables.py` 能重建的表**（8 张：
   `norm_item`/`material`/`clause`/`std_conv`/`text_table`/`bq_rule`/`bq_rule_ocr_candidate`/`standard_registry`）。
   凡不由这两个脚本生成的派生表**一律不进该库**；要进先改脚本，否则只出 CSV/独立库。
   2026-11-08 已把 11 张派生表导出到 `out\\gld_derived_export\\`（65,648 行 / 14.4 MB，`_manifest.json` 记行数/列/sha256/有效性/再生方式），
   并在 `extract_gld.py` 的 `os.remove(dbp)` 前加了**自动导出保护**，今后重建不再丢资产。"""
assert old8b in d, "③-2 锚点未命中"
d = d.replace(old8b, new8b)

open(p, "w", encoding="utf-8", newline="").write(d)
print("== 05 已改：%d → %d 字" % (n0, len(d)))
for kw in ["sqlite_master` 命中 0", "BidTemplate", "GBQ_N.GSP", "凡不由这两个脚本生成的派生表"]:
    print("   %-30s %s" % (kw, "✔" if kw in d else "✘"))
print("   旧说法「本文件由计价引擎独写」残留:", d.count("本文件由计价引擎独写"))
