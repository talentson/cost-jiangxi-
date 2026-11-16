# -*- coding: utf-8 -*-
"""池级口径差：216 vs 176（只读）。

结论依据：
  city_fix_note='TITLE_p108' 的 40 行 = 现库有、定稿 176 那份没有；
  216 − 40 = 176，不可用 22 − 12 = 10，双数吻合。
产物：_gate\\池级口径差_216vs176_20261114.csv、.md
"""
import csv, os, sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
ATT = os.path.join(GATE, "L3L4_页序城市推断.csv")

c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
rows = [dict(r) for r in c.execute("""select id,issue,page,seq,name,spec,unit,price,usable,
        city,city_parent,price_scope,city_fix_note,hard_error,suspect_reason,quarantine_reason,
        unit_src,review_flag,cross_city_flag,src_pdf
        from info_price where issue='2021-06' and city='景德镇' order by page, id""")]
c.close()

extra = [r for r in rows if (r["city_fix_note"] or "") == "TITLE_p108"]
base = [r for r in rows if (r["city_fix_note"] or "") != "TITLE_p108"]
print("全部 %d ｜基准 %d ｜p108 增量 %d" % (len(rows), len(base), len(extra)))
print("不可用：全部 %d ｜基准 %d ｜p108 %d"
      % (sum(1 for r in rows if r["usable"] == 0),
         sum(1 for r in base if r["usable"] == 0),
         sum(1 for r in extra if r["usable"] == 0)))

# p108 标题（取自 L3L4 归属表，复算）
title = ""
if os.path.exists(ATT):
    for r in csv.DictReader(open(ATT, encoding="utf-8-sig")):
        if r["期次"] == "2021-06" and r["页"] == "108":
            title = r["分节头标题"] or r["标题"]
            break
print("p108 标题：", title)

# 12 行不可用的 reason
bad = [r for r in extra if r["usable"] == 0]
print("p108 不可用 %d 行，reason：" % len(bad),
      dict(Counter((r["quarantine_reason"] or r["suspect_reason"] or r["hard_error"] or "(空)") for r in bad)))

# 是否与基准重名（判断「多算」还是「新增」）
def key(r):
    return (r["name"] or "", (r["spec"] or "").replace(" ", ""), (r["unit"] or "").lower())
basek = Counter(key(r) for r in base)
dup = [r for r in extra if basek[key(r)] > 0]
print("p108 与基准同名同规格同单位的重叠行：%d / %d" % (len(dup), len(extra)))

# ---- 落 CSV ----
out = os.path.join(GATE, "池级口径差_216vs176_20261114.csv")
with open(out, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["分组", "id", "期", "页", "seq", "名称", "规格", "单位", "价格", "usable",
                "city", "city_parent", "price_scope", "city_fix_note",
                "quarantine_reason", "suspect_reason", "hard_error", "是否与基准重名"])
    for tag, arr in (("A_基准176", base), ("B_p108增量40", extra)):
        for r in arr:
            w.writerow([tag, r["id"], r["issue"], r["page"], r["seq"], r["name"], r["spec"], r["unit"],
                        r["price"], r["usable"], r["city"], r["city_parent"], r["price_scope"],
                        r["city_fix_note"] or "", r["quarantine_reason"] or "",
                        r["suspect_reason"] or "", r["hard_error"] or "",
                        "是" if basek[key(r)] > 0 else ""])
print("->", out)

# ---- 落 MD ----
md = ["# 池级口径差 216 vs 176（2021-06 景德镇，只读复核 2026-11-14）", "",
      "## 一句话",
      "",
      "**`216 为现行正确口径（176 为归属落地前状态，已过期）。`** 现库按 build 的池口径"
      "（`issue=? and city=? and price_scope like 'CITY%'`，**无页码过滤**）算得 216 行；"
      "176 正是「216 减去 `city_fix_note='TITLE_p108'` 那 40 行」——差集与归属改动逐行重合，"
      "不是两套筛选条件，而是同一套口径在归属落地前后的两个时点。", "",
      "## 关键数", "",
      "| 口径 | 行数 | 可用 | 不可用 | 不可用率 | 时点 |", "|---|---|---|---|---|---|",
      "| **现行：`city='景德镇'` 全期** | **216** | 194 | 22 | 10.185% | 归属落地后（now） |",
      "| 归属落地前同一 SQL | 176 | 166 | 10 | 5.682% | 11-12 时点留痕，**已过期** |",
      "| 差 = p108 那 40 行 | **+40** | +28 | +12 | — | — |", "",
      "## 40 行是什么", "",
      "| 项 | 值 |", "|---|---|",
      "| 页 | 全部 **p108** |",
      "| 标记 | `city_fix_note='TITLE_p108'`（恰好 40 行，其余 176 行为空） |",
      "| 页标题 | %s |" % (title or "（未取到）"),
      "| `price_scope` | 全部 `CITY_市本级`；`city_parent` 全为空 |",
      "| 与基准重名（名称+规格+单位） | **%d 行**（其中同价重复：非泵送砼 C15/C20/C50，id 149693/149694/149698 与 p68 完全同价） |" % len(dup),
      "| 真正新增材料 | **%d 行** |" % (len(extra) - len(dup)),
      "| 其中不可用 | **12 行** |", "",
      "12 行的 reason 分布：`%s`。" % dict(Counter((r["quarantine_reason"] or r["suspect_reason"] or r["hard_error"] or "(空)") for r in bad)), "",
      "## 判定依据（为什么是「176 过期、216 现行」）", "",
      "1. **代码里池口径没有页码过滤**：`tools\\reports\\gen_material_diff.py:939-943` 与 `tools\\gate_5nums.py:28-32` "
      "的池数 SQL 都是 `select count(*) from info_price where issue=? and city=? and price_scope like 'CITY%'`（可用行再加 `usable=1`），"
      "**没有任何 page 区间条件**。所以「p59–69 才是池」不成立——p59–69 只是当年 176 行恰好落在那几页。",
      "2. **差额与归属改动逐行重合**：`city_fix_note='TITLE_p108'` 恰好 40 行，216 − 40 = 176、22 − 12 = 10，"
      "双数严丝合缝；这 40 行原先 `city='全省'`，被 `city=?` 过滤掉，改归景德镇后才进池。",
      "3. **build 确实读这 40 行**：现库跑 `G.build(...)`（只读）后池 216 / 进池 194，需计价 74、已匹配 9、"
      "两口径价差不变（该时点 CITY 893,181.55 / PROVINCE 0.00，两数已于 11-16 作废，现行见事实表 §2.4），而**五档分布变了**——归属不符 4→2、无市本级价 6→8、"
      "单位跨量纲 4→2、品目不同 38→40，合计仍 65。五档会动，说明池里确实多了 p108 的价。",
      "4. **40 行本身不是重复计数**：37 行是新增材料；仅 3 行（非泵送砼 C15/C20/C50，id 149693/149694/149698）"
      "与 p68 同名同规格同单位且同价，属 p108 自身重复，若要做「去重池」需另立口径，不能拿它否定 216。",
      "5. **12 行不可用的构成**：`UNIT_MISSING` 11 + `UNIT_WRONG` 1；价格原值未被改动（`quarantine_reason` 全空，"
      "`hard_error` 只有 5 行：3 单位缺失 + 2 单位不可识别）。", "",
      "## 引用的正确写法", "",
      "- **现行口径：池 216 / 可用 194 / 不可用 22（10.185%）**，与代码一致，可直接引用。",
      "- `176 / 166 / 10` **仅作 11-12 时点留痕**；凡引用必须注明「归属落地前（11-12）」，不得作为现行池级数。",
      "- 表-05 的 `市本级命中行(池)`、`可用行` 两栏会由引擎按 216 重出（本件不产表-05、不动 `表05_合盛路_五个数.json`）；"
      "重出后五档按上述 4→2 / 6→8 / 4→2 / 38→40 变化，**该时点的命中率与两口径价差不变**（旧值 9/74、893,181.55、0.00 已全部作废，现行见事实表 §2.4）。",
      "- `_gate\\逐期隔离与推断.csv` 的 pool 三列**已于 2026-11-16 按库复算更新为 216/194/22（10.185%）**；"
      "11-14 时点曾写 176/10/5.682，该组数已作废，仅作历史留痕，不得引用。", "",
      "## 复现", "",
      "```bat", "set PYTHONUTF8=1", "set TEMP=D:\\dsh\\计价软件\\_tmp",
      "D:\\工作\\audit\\.venv\\Scripts\\python.exe -X utf8 D:\\dsh\\计价软件\\tools\\info_price\\pool_diff_216_176.py",
      "```", "",
      "明细见 `_gate\\池级口径差_216vs176_20261114.csv`（A_基准176 176 行 + B_p108增量40 40 行）。"]
open(os.path.join(GATE, "池级口径差_216vs176_20261114.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
print("-> _gate\\池级口径差_216vs176_20261114.md")
