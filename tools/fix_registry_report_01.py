# -*- coding: utf-8 -*-
"""① 修 gld.sqlite.table_registry 死链（conv_coverage 表不存在）
   ② 重写 out\\换算与组价\\报告_接口.md 的 §1/§3（§2 材料替换池保留）
   ③ 01 补 §25（元数据两层级实测）+ §14 第 5 条 + 登记表补 §23/§24/§25
"""
import os, sqlite3, shutil

ROOT = r"D:\dsh\计价软件"
OD = os.path.join(ROOT, "out")
DB = os.path.join(OD, "gld.sqlite")

# ---------------- ① table_registry ----------------
c = sqlite3.connect(DB)
cur = c.cursor()
print("== 修正前")
for r in cur.execute("SELECT name,status,replaced_by FROM table_registry ORDER BY name"):
    print("   ", r)

cur.execute("DELETE FROM table_registry WHERE name='conv_coverage'")
cur.execute("UPDATE table_registry SET status=?, replaced_by=?, note=? WHERE name=?",
            ("已作废", "",
             "原登记名 conv_coverage 的表在 gld.sqlite 内从未存在（登记簿指死链，已删该行）；"
             "本表是库内唯一实际覆盖率表，覆盖率由 sid↔rec_id 编号巧合算得，不得引用。"
             "备份件 out\\gld_derived_export\\conv_coverage_invalid.csv",
             "conv_coverage_invalid"))
cur.execute("UPDATE table_registry SET replaced_by=?, note=? WHERE name=?",
            ("",
             "with_conv 全 0，来自旧 std_conv 滑窗错解；原 replaced_by 指向不存在的 conv_coverage，"
             "已置空（无有效替代）",
             "coverage_stat_deprecated"))
cur.execute("UPDATE table_registry SET note=? WHERE name=?",
            ("sid 恒等抄入 norm_rec_id（identity 6283/6283 = 100%），非语义匹配；"
             "sid=651 规则「挡土板内人工挖槽坑 人工*1.43」错挂 norm 5-242「设备基础组合钢模板」；"
             "全表作废，保留作证伪证据",
             "conv_norm_link"))
c.commit()
print("")
print("== 修正后")
for r in cur.execute("SELECT name,status,replaced_by FROM table_registry ORDER BY name"):
    print("   ", r)
print("   conv_coverage 表存在=", cur.execute(
    "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='conv_coverage'").fetchone()[0])
c.close()

# ---------------- ② 报告_接口.md ----------------
p = os.path.join(OD, "换算与组价", "报告_接口.md")
t = open(p, encoding="utf-8").read()
i1 = t.find("## 1. `conv_norm_link`")
i2 = t.find("## 2. `material_swap_pool`")
i3 = t.find("## 3. 表清理")
assert 0 <= i1 < i2 < i3, (i1, i2, i3)

new1 = """## 1. `conv_norm_link`：**整表作废（2026-11-07 数据侧证伪，2026-11-08 复核确认）**

> **原结论「关联率 85.30%」与 17 册分册率全部撤回，不得引用。**
>
> **证伪证据（身份撞号）**：称「已关联」的 6,283 条**全部满足 `sid == norm_rec_id`**，非恒等 **0 条
> （identity 6283/6283 = 100.00%）**；未关联的 1,083 条只是 `sid` 超出该册 `norm_item.rec_id` 取值域。
> 即把 `sid` 原样抄进 `norm_rec_id`，不是关联。
>
> 反例：`sid = 651` 的规则原文是「挡土板内人工挖槽坑 人工*1.43」，却挂到 `norm_code='5-242'`
> 「设备基础(块体≤100m3) 组合钢模板 木支撑」——与被换算子目毫无关系。
>
> **正确结论**：`std_conv_struct.sid` / `rec_id` 是换算记录自增序，`norm_item.rec_id` 是子目索引记录号，
> 两条独立序列；「换算 → 定额子目」关联键**在明文层不存在**。要恢复必须重解 `标准换算数据.dat`
> 四类定长记录（系数/配比/每增减/替换，布局不同）。
>
> 产物状态：`conv_norm_link.csv` 已加 `valid=0` + `invalid_reason`；`conv_coverage.csv` 已改名
> `conv_coverage_INVALID.csv`（20 行 valid=0）。

"""

new3 = """## 3. 表清理（2026-11-08 按实测修正）

- **`conv_coverage` 这张表在 `gld.sqlite` 里从来不存在**（登记簿 `table_registry` 指向死链）；
  库内只有 `conv_coverage_invalid`（20 行，已作废）。已删除死链行，并把说明并到 `conv_coverage_invalid`。
- `coverage_stat` → `coverage_stat_deprecated`（已废弃，`with_conv` 全 0）；其 `replaced_by` 原指向
  不存在的 `conv_coverage`，**已置空**（无有效替代，不是「方向反了」而是指向空表）。
- `conv_norm_link`：已作废，`norm_rec_id`/`norm_code`/`norm_name` 非空 0 行。
- **仍有效**：`std_conv_struct` 规则内容（`name`/`conv_name`/`coef`/`byte_off`，7,366 条，去重 539 规则）；
  `material_swap_pool`（见 §2）。`sid`/`rec_id` 列禁止当子目 ID join。
"""
t2 = t[:i1] + new1 + t[i2:i3] + new3
open(p, "w", encoding="utf-8", newline="").write(t2)
print("")
print("== 报告_接口.md 重写：%d 行 → %d 行" % (len(t.split("\n")), len(t2.split("\n"))))

# ---------------- ③ 01 ----------------
p1 = os.path.join(ROOT, "01-广联达数据格式.md")
bak = p1 + ".bak_1108a"
if not os.path.exists(bak):
    shutil.copy2(p1, bak)
d = open(p1, encoding="utf-8").read()

anchor_reg = "| §22 | 22. GBQ7 对象流的字段结构件与计算表达式（v0.5，2026-11-07） | 计价数据 | 2026-11-07 |"
assert anchor_reg in d
d = d.replace(anchor_reg, anchor_reg + """
| §23 | 23. 多套标准支撑（用户架构要求落地，2026-11-07） | 计价数据 | 2026-11-07 |
| §24 | 24. 标准换算：`sid/rec_id` 不是子目 ID，覆盖率类数字无效（2026-11-07） | 计价数据 | 2026-11-07 |
| §25 | 25. 工程元数据的两个层级：`ClassificationID` 语义随节变（2026-11-08，85 样本实测） | 计价数据 | 2026-11-08 |""")

anchor14 = "4. 所有条数均来自实测或元数据 `校验.html`；不一致处标「待核实」，不取中间值。"
assert anchor14 in d
d = d.replace(anchor14, anchor14 + """
5. **`out\\gld.sqlite` 只放 `tools\\extract_gld.py` / `multistandard_tables.py` 能重建的表**（8 张：
   `norm_item`/`material`/`clause`/`std_conv`/`text_table`/`bq_rule`/`bq_rule_ocr_candidate`/`standard_registry`）。
   其余派生表一律不进该库；重建库会清掉它们。2026-11-08 已把 11 张不可再生表导出到
   `out\\gld_derived_export\\`（65,648 行 / 14.4 MB，`_manifest.json` 记行数/列/sha256/有效性与再生方式）。
   新规矩：**凡不由这两个脚本生成的表，一律不进 `gld.sqlite`**；要进先改脚本，否则只出 CSV/独立库。""")

anchorA = "## 附录 A：广联达取费模型字段映射"
assert anchorA in d
sec25 = """## 25. 工程元数据的两个层级：`ClassificationID` 语义随节变（2026-11-08 实测 85 样本）

> **本轮订正**：此前「`ClassificationID` 两层冲突、以单位工程级为准」的说法**撤回**。
> 实测 80 个 `.GBQ4` + 5 个 `.GBQ6`：`ClassificationID` 出现在**三个不同的 INI 节**里，装的是**三类不同东西**；
> 不是同一个字段在两层打架，两层**不可互相覆盖，必须分开读、分别归轴**。

### 25.1 实测分布（85 个真实工程，`samples\\GBQ样本\\`）

| 扩展名 | 容器条目 | INI 节 | `ClassificationID` 取值 | 条数 | 语义 / 归轴 |
|---|---|---|---|---|---|
| `.GBQ4`（80） | `Config/GBQ/Config.ini`（130 B） | `[JobTemplate]` | `JiangXi2004` | **73** | 工程模板 / 定额序列代号 → **定额轴（仅序列级）** |
| `.GBQ4`（80） | `Config/GBQ/Config.ini` | `[JobTemplate]` | `JiangXi2017` | **7** | 同上 |
| `.GBQ6`（5） | `GSPFiles/Config.ini` | `[BidTemplate]` | `江西13清单规范XML3.3标准` | **5**（每个文件 1 条） | 清单规范 / 标书模板 → **清单轴** |
| `.GBQ6`（5） | `GSPFiles/Config.ini` | `[<N>]`（N = 2,3,5,6,7,8,…） | `JiangXi2017` | **49** | 单位工程的定额序列代号 → **定额轴（仅序列级）** |

- **`[<N>]` 与 `GSPFiles/GBQ_N.GSP` 一一对应**（实测 5 人民医院清单内：`[2][5][6][7][8][9][10][11][12][15][16][17][20][21]` 共 14 节，
  恰好对应 14 个 `GBQ_N.GSP`），即「节号 = 单位工程序号」。
- 5 个 GBQ6 里都是 `[BidTemplate]` 1 条 + `[<N>]` N 条并存，所以「一文件多值」是**设计如此**，不是冲突。
- 关键旁证：单位工程节的 `JiangXi2017` 与 §22 从 GBQ7 对象流解出的 `NormDBSerialID=JiangXi2017` **同值**
  → 该字段确实是**定额库序列**，不是清单规范。
- 复现：`python tools\\scan_classificationid_all.py`（全量计数）；`tools\\dump_gbq6_config_ini.py`、
  `tools\\dump_gbq4_config_ini.py`（节名与原文）。

### 25.2 口径真源在哪（清单轴 / 定额轴分表）

| 轴 | `.GBQ4`（80/80 明文可读） | `.GBQ6`（5/5） |
|---|---|---|
| **清单规范** | **ZIP 归档注释 `[General] BQAccordingAs`** = `工程量清单项目计量规范(2013-江西)`，**80/80** | `GSPFiles/Config.ini [BidTemplate] ClassificationID` = `江西13清单规范XML3.3标准`，**5/5** |
| **定额** | **ZIP 归档注释 `[General] AccordingAs`**：建装 2004 **50**、市政 2006 **23**、市政 2017 **4**、房建 2017 **3**（合 80） | 只有序列代号 `JiangXi2017`；**具体哪本定额在明文层找不到 → 待核实**（疑在加密 `GSPFiles/Bid.GSP`） |
| 金额 / 税 | 注释 `[General] ProjectAmount` / `TaxMethod`（文字：增值税、一般计税法） | `Overview.ini [General] ProjectAmount` / `TaxMethod`（数字 1）/ `TaxAdjust` / `TaxAdjustID` |

> GBQ4 归档注释实例（`samples\\GBQ样本\\19#楼室外钢梯.GBQ4`，ZIP comment 279 B）：
> `BQAccordingAs=工程量清单项目计量规范(2013-江西)`、`AccordingAs=江西省建筑装饰装修工程消耗量定额及统一基价表(2004)`、
> `Trade=金属结构制作安装工程`、`ProjectAmount=72972.81`、`TaxMethod=增值税`。
> GBQ6 侧 `[BidTemplate]` 带 `BidHashValue`/`BidHashIdent=BidHash`（标书模板哈希），
> 与 `[<N>]` 的 `HashValue`/`TemplateHashIdent=清单计价模板Hash` 是两套哈希标识 → 佐证两节语义不同。

### 25.3 硬规则（取代旧说法）

1. **`ClassificationID` 只当模板线索**，不得当清单标准判定依据。判清单口径看 `BQAccordingAs`（GBQ4）
   或 `[BidTemplate].ClassificationID`（GBQ6）。
2. **判定额口径**看 `AccordingAs`（GBQ4 有全称）；GBQ6 只有序列 `JiangXi2017`，**判不出具体册号 → 标「待核实」**，
   不得用序列代号冒充册号。
3. 两层级**分开读、分别归轴**，禁止用任一层覆盖另一层；两值不同不是「冲突」，是不同字段。
4. 留痕必须记三项：`source_entry`（ZIP 条目）、`source_layer`（归档注释 / JobTemplate / BidTemplate / 单位工程）、
   `source_value`。口径判定顺序仍按 `00-概览与方案.md`：合同 → 招标/签约日期 → 元数据兜底。

---

"""
d = d.replace(anchorA, sec25 + anchorA)
open(p1, "w", encoding="utf-8", newline="").write(d)
print("== 01 已改：登记表 +3 行、§14 +第5条、新增 §25（%d 字）" % len(sec25))
print("   总行数:", len(d.split("\n")))
