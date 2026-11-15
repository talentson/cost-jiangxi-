# -*- coding: utf-8 -*-
"""迁库后同步文档：05 §1/§1.1（7 张原料表 + 派生库）、05 §8.5、01 §14.5，并建 samples\\导出\\ 说明。"""
import os, shutil, sqlite3

ROOT = r"D:\dsh\计价软件"
OD = os.path.join(ROOT, "out")
G = os.path.join(OD, "gld.sqlite")
D = os.path.join(OD, "gld_derived.sqlite")
gs, ds = os.path.getsize(G), os.path.getsize(D)
print("gld.sqlite %d B / %.2f MB ; gld_derived.sqlite %d B / %.2f MB"
      % (gs, gs / 1048576, ds, ds / 1048576))

# ---------------- 05 ----------------
p5 = os.path.join(ROOT, "05-数据底座与三库关系.md")
b5 = p5 + ".bak_1108b"
if not os.path.exists(b5):
    shutil.copy2(p5, b5)
d = open(p5, encoding="utf-8").read()
n0 = len(d)

old = "| `out\\gld.sqlite` | 25,288,704 B / 11:27:42 | `tools\\extract_gld.py`（L365 写库） | 广联达**索引层唯一事实源** |"
new = ("| `out\\gld.sqlite` | **%s B** / 2026-11-08 迁库后 | `tools\\extract_gld.py`（5 张）+ "
       "`tools\\multistandard_tables.py`（2 张） | 广联达**原料索引唯一事实源**（**7 张原料表**） |\n"
       "| `out\\gld_derived.sqlite` | %s B | `tools\\migrate_derived_to_own_db.py` | **派生表库**（12 张，"
       "含已作废的换算/覆盖率证据；CSV 备份 `out\\gld_derived_export\\`） |") % (
    "{:,}".format(gs), "{:,}".format(ds))
assert old in d, "05 §1 表锚点未命中"
d = d.replace(old, new)

old11 = """### 1.1 `gld.sqlite`（5 表）"""
new11 = """### 1.1 `gld.sqlite`（7 张原料表，2026-11-08 迁库后实测）

> **规矩（Chief 2026-11-08）**：`gld.sqlite` 只放 `extract_gld.py` / `multistandard_tables.py` 能重建的表。
> 12 张派生表已迁到 `out\\gld_derived.sqlite`（见 §1.1.1），重建 `gld.sqlite` 不再丢资产。"""
assert old11 in d, "05 §1.1 标题未命中"
d = d.replace(old11, new11)

oldtab = """| `text_table` | 7,616 | 工作内容/附注文本表 |
"""
newtab = """| `text_table` | 7,616 | 工作内容/附注文本表 |
| `bq_rule` | **20,879** | 清单/定额计算规则（清单 1,710 + 定额 19,169） |
| `standard_registry` | 15 | 标准域登记（定额序列/清单库/费用文件） |

#### 1.1.1 `gld_derived.sqlite`（12 张派生表，2026-11-08 迁出）

| 表 | 条数 | 状态 |
|---|---|---|
| `std_conv_struct` | 7,366 | 部分有效（规则内容有效；`sid/rec_id` 不得当子目 ID） |
| `material_swap_pool` | 35,743 | 有效资产（7,694 族材料替换池） |
| `material_alias` | 7,694 | 有效资产 |
| `mix_material` | 6,261 | 部分有效（组成用量不可得） |
| `conv_norm_link` | 7,366 | **已作废**（sid 恒等撞号 6283/6283） |
| `conv_coverage_invalid` | 20 | **已作废**（`conv_coverage` 原表从未存在，死链已清） |
| `coverage_stat_deprecated` | 20 | 已废弃（`with_conv` 全 0） |
| `conversion_rule` | 539 | 留档 |
| `conversion_rule_fj2017` | 566 | 留档 |
| `boq_norm_map` | 68 | 候选（需人工确认） |
| `bq_rule_ocr_candidate` | 470 | 候选（2024 国标 OCR，未晋级；单位仅 4/470） |
| `table_registry` | 12 | 元数据（死链已清，`replaced_by` 全空） |
"""
assert oldtab in d, "05 §1.1 表尾锚点未命中"
d = d.replace(oldtab, newtab)

old85 = """5. **`out\\gld.sqlite` 只放 `tools\\extract_gld.py` / `multistandard_tables.py` 能重建的表**（8 张：
   `norm_item`/`material`/`clause`/`std_conv`/`text_table`/`bq_rule`/`bq_rule_ocr_candidate`/`standard_registry`）。
   凡不由这两个脚本生成的派生表**一律不进该库**；要进先改脚本，否则只出 CSV/独立库。
   2026-11-08 已把 11 张派生表导出到 `out\\gld_derived_export\\`（65,648 行 / 14.4 MB，`_manifest.json` 记行数/列/sha256/有效性/再生方式），
   并在 `extract_gld.py` 的 `os.remove(dbp)` 前加了**自动导出保护**，今后重建不再丢资产。"""
new85 = """5. **`out\\gld.sqlite` 只放 `tools\\extract_gld.py` / `multistandard_tables.py` 能重建的 7 张原料表**
   （`norm_item`/`material`/`clause`/`std_conv`/`text_table`/`bq_rule`/`standard_registry`）。
   凡不由这两个脚本生成的派生表**一律不进该库**；要进先改脚本，否则放 `out\\gld_derived.sqlite`。
   2026-11-08 已落地：12 张派生表**迁到独立库** `out\\gld_derived.sqlite`（15.32 MB，登记簿 12 行、死链清零），
   `gld.sqlite` 由 20 张减到 **7 张**（83.61 → 68.29 MB）；同时导出 13 张 CSV 到 `out\\gld_derived_export\\`
   （66,127 行 / 14.6 MB，`_manifest.json` 记 sha256 与有效性）。`extract_gld.py` 重建前自动备份派生库，
   `bq_rule_ocr_candidate` 已改写到派生库，**重建后仍为 7 张**。"""
assert old85 in d, "05 §8.5 锚点未命中"
d = d.replace(old85, new85)
open(p5, "w", encoding="utf-8", newline="").write(d)
print("== 05 已改：%d → %d 字" % (n0, len(d)))

# ---------------- 01 §14 ----------------
p1 = os.path.join(ROOT, "01-广联达数据格式.md")
b1 = p1 + ".bak_1108b"
if not os.path.exists(b1):
    shutil.copy2(p1, b1)
t = open(p1, encoding="utf-8").read()
n1 = len(t)
old01 = """5. **`out\\gld.sqlite` 只放 `tools\\extract_gld.py` / `multistandard_tables.py` 能重建的表**（8 张：
   `norm_item`/`material`/`clause`/`std_conv`/`text_table`/`bq_rule`/`bq_rule_ocr_candidate`/`standard_registry`）。
   其余派生表一律不进该库；重建库会清掉它们。2026-11-08 已把 11 张不可再生表导出到
   `out\\gld_derived_export\\`（65,648 行 / 14.4 MB，`_manifest.json` 记行数/列/sha256/有效性与再生方式）。
   新规矩：**凡不由这两个脚本生成的表，一律不进 `gld.sqlite`**；要进先改脚本，否则只出 CSV/独立库。"""
new01 = """5. **`out\\gld.sqlite` 只放 `tools\\extract_gld.py` / `multistandard_tables.py` 能重建的 7 张原料表**
   （`norm_item`/`material`/`clause`/`std_conv`/`text_table`/`bq_rule`/`standard_registry`）。
   凡不由这两个脚本生成的表，**一律不进 `gld.sqlite`**；要进先改脚本，否则放独立库。
   2026-11-08 已落地：12 张派生表迁到 `out\\gld_derived.sqlite`（登记簿 12 行、死链清零），
   `gld.sqlite` 20 张 → **7 张**（83.61 → 68.29 MB），另导出 13 张 CSV 到 `out\\gld_derived_export\\`
   （66,127 行 / 14.6 MB，`_manifest.json` 记 sha256/有效性）；`extract_gld.py` 重建前自动备份派生库，
   `bq_rule_ocr_candidate` 已改写到派生库，**重建后仍为 7 张**（复现 `tools\\verify_migration.py`）。"""
assert old01 in t, "01 §14.5 锚点未命中"
t = t.replace(old01, new01)
open(p1, "w", encoding="utf-8", newline="").write(t)
print("== 01 已改：%d → %d 字" % (n1, len(t)))

# ---------------- samples\导出 ----------------
sd = os.path.join(ROOT, "samples", "导出")
os.makedirs(sd, exist_ok=True)
rp = os.path.join(sd, "README.md")
if not os.path.exists(rp):
    open(rp, "w", encoding="utf-8", newline="").write("""# 真实工程明细导出件（待用户操作）

引擎与验收都缺「真实工程的清单/定额/合价明细」；85 个 GBQ4/GBQ6 样本只有工程级元数据
（`out\\工程级口径元数据.json`）与外壳，行级明细在加密容器里，明文不可得。

**请用户在广联达 GCCP 中导出（一份即可跑通整条链路）：**

1. 打开 `samples\\GBQ样本\\高新区航空小镇…审定2021.6.GBQ6`（已有工程级金额 113,534,078.10）
2. 菜单「导出」→ **Excel（带清单层次）** 或「电子标书」→ 江西 2013 口径 XML（V3.5）
3. 存到本目录，命名 `白改黑审定2021.6_导出.xlsx`（或 `.xml`）

**导入后要核的字段**：清单编码/名称/单位/工程量、定额编号/名称/单位/含量、
人材机单价与合价、管理费/利润/规费/税金、单项工程→单位工程→分部→清单→子目 五级层次。

导入脚本：`tools\\engine\\36_import_real_export.py`（A 轨）。真实件未到时，任何「价差」「审减」结论都标待核实。
""")
    print("== 建 samples\\导出\\README.md")
else:
    print("== samples\\导出\\README.md 已存在")
