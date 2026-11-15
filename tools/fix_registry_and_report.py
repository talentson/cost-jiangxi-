# -*- coding: utf-8 -*-
"""修 table_registry 方向矛盾 + 重写 报告_接口.md 的 §1/§3（§2 材料替换池保留）。"""
import os, sqlite3

OD = r"D:\dsh\计价软件\out"
D = os.path.join(OD, "换算与组价")
DB = os.path.join(OD, "gld.sqlite")

c = sqlite3.connect(DB)
cur = c.cursor()
cur.execute("""UPDATE table_registry SET status='已作废',
               note='with_conv 由 sid↔rec_id 巧合派生（房建2017 实锤 454/625），全表无效',
               replaced_by='' WHERE name='conv_coverage'""")
cur.execute("""UPDATE table_registry SET status='已作废',
               note='wrap 表 with_conv 全 0；其 replaced_by 原先指向同为作废的 conv_coverage，方向反了，已断开',
               replaced_by='' WHERE name='coverage_stat_deprecated'""")
cur.execute("""UPDATE table_registry SET status='已作废',
               note='sid 恒等抄入 norm_rec_id（identity 6283/6283）；sid=651 规则「挡土板内人工挖槽坑」错挂 5-242 设备基础钢模板',
               replaced_by='' WHERE name='conv_norm_link'""")
c.commit()
print("== table_registry 修正后")
for r in cur.execute("SELECT name, status, replaced_by FROM table_registry WHERE name LIKE '%conv%' OR name LIKE '%coverage%' ORDER BY name"):
    print("   ", r)
c.close()

# ---------- 重写报告_接口.md ----------
p = os.path.join(D, "报告_接口.md")
t = open(p, encoding="utf-8").read()
i1 = t.find("## 1. `conv_norm_link`")
i2 = t.find("## 2. `material_swap_pool`")
i3 = t.find("## 3. 表清理")

new1 = """## 1. `conv_norm_link`：**整表作废（2026-11-07 数据侧证伪）**

> **本节原结论「85.30% 关联成功率」及 17 册分册率全部撤回，不得引用。**
>
> **证伪证据（身份撞号，非语义匹配）**：`conv_norm_link` 的「已关联 6,283 条」**全部满足 `sid == norm_rec_id`**，
> 非恒等 **0 条（identity 6283/6283 = 100.00%）**；未关联的 1,083 条只是 `sid` 超出该册 `norm_item.rec_id` 取值域。
> 即把 `sid` 原样抄进 `norm_rec_id`，不是关联。
>
> 反例：`sid = 651` 的换算规则原文是「挡土板内人工挖槽坑 人工*1.43」，却被挂到 `norm_code='5-242'`
> 「设备基础(块体≤100m3) 组合钢模板 木支撑」——与被换算子目毫无关系。
> 同一巧合即 `conv_coverage` 的 6,283 / 7.29%（房建2017 报 454/625）。
>
> **正确结论**：「换算 → 定额子目」关联键**在明文层不存在**；`std_conv_struct.sid` / `rec_id` 是换算记录自增序，
> `norm_item.rec_id` 是子目索引记录号，两条独立序列。要恢复该能力，必须重解 `标准换算数据.dat` 的四类定长记录
> （系数/配比/每增减/替换，布局不同）。
>
> 产物状态：`conv_norm_link.csv` 已加 `valid=0` 与 `invalid_reason` 两列（原文件备份 `.bak`）；
> `conv_coverage.csv` 已改名 `conv_coverage_INVALID.csv` 并加 `valid=0`。

"""

new3 = """## 3. 表清理（已按证伪结论修正）

- `coverage_stat` → 重命名 `coverage_stat_deprecated`（状态：已废弃；`with_conv` 全 0，来自旧 `std_conv` 滑窗错解）。
  **其 `replaced_by` 原先指向 `conv_coverage`，而后者同样作废——方向反了，已断开置空。**
- `conv_coverage`：原登记「唯一事实源」，**已改为「已作废」**（`replaced_by` 置空），理由见 §1。
- `conv_norm_link`：状态「已作废」，`norm_rec_id`/`norm_code`/`norm_name` 非空 0 行。
- **仍有效**：`std_conv_struct` 规则内容（`name`/`conv_name`/`coef`/`byte_off`，7,366 条，去重 539 规则）；
  `material_swap_pool`（见 §2）。`sid`/`rec_id` 列禁止当作子目 ID join。
"""
if i1 >= 0 and i2 > i1 and i3 > i2:
    t2 = t[:i1] + new1 + t[i2:i3] + new3
    open(p, "w", encoding="utf-8", newline="").write(t2)
    print("")
    print("== 报告_接口.md 已重写：§1 作废 + §3 方向修正，§2 材料替换池原样保留")
    print("   行数 %d → %d" % (len(t.split(chr(10))), len(t2.split(chr(10)))))
else:
    print("!! 章节定位失败:", i1, i2, i3)
