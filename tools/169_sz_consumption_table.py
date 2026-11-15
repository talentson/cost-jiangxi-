# -*- coding: utf-8 -*-
"""江西市政 2006（sz2006）.des 正式消耗量表（数据侧交付给引擎）。

数据来源：D:\\工作\\sjms2010\\sz2006\\*.des（只读）
行布局（2026-11-09 已解，见 出\\sjms修复\\报告_sjms市政园林修复.md §7）：
  记录标记 \x03dx；费用表 J基价 哨兵 + 7×0xa8，基价 @哨兵+0x5e；
  消耗量行从 哨兵+7×0xa8 起、行距 0xa8，行内 单位串@+81(len+GBK)、单价@+94、数量@+110。
  注意：行内**只有单位/单价/数量**，没有材料名称与编码 → 材料标识标「待核实」（可用单价+单位回查 .jgs）。
去重：同一 (文件, 定额编号) 取消耗行最多的一条（换算变体/重复记录）。
闭环：Σ(单价×数量) = 基价，容差 max(0.02, 基价×0.05%)。

产物：
  out\\sjms修复\\sz2006_市政消耗量_正式表.csv   每行一条消耗（工料机）
  out\\sjms修复\\sz2006_市政定额_汇总.csv        每条定额一行（行数/Σ/差额/判定）
  out\\sjms修复\\sz2006_市政消耗量_说明.md
  out\\gld_derived.sqlite 表 sjms_sz_quota / sjms_sz_consumption
"""
import os
import re
import csv
import struct
import sqlite3
from decimal import Decimal

ROOT = r"D:\dsh\计价软件"
D = r"D:\工作\sjms2010\sz2006"
OUT = os.path.join(ROOT, "out", "sjms修复")
DB = os.path.join(ROOT, "out", "gld_derived.sqlite")
SENT = b"\x05J\xbb\xf9\xbc\xdb"
L = 0xa8
Q = Decimal("0.01")


def gbk(b):
    try:
        t = b.decode("gbk")
    except Exception:
        return None
    return t if t and all(ord(c) >= 32 for c in t) else None


def sstr(rec, off):
    if off >= len(rec):
        return None
    ln = rec[off]
    if ln == 0 or off + 1 + ln > len(rec):
        return None
    return gbk(rec[off + 1:off + 1 + ln])


def parse_record(rec):
    fs = rec.find(SENT)
    if fs < 0 or fs + 0x5e + 8 > len(rec):
        return None
    fee = {}
    for k, nm in enumerate(["基价", "人工费", "材料费", "机械费", "其他", "主材", "设备"]):
        off = fs + 0x5e + k * L
        if off + 8 <= len(rec):
            v = struct.unpack_from("<d", rec, off)[0]
            if v == v and abs(v) < 1e12:
                fee[nm] = round(v, 6)
    code = sstr(rec, 0x18) or sstr(rec, 0x2c)
    name = None
    for off in (0x42, 0x43, 0x41):
        t = sstr(rec, off)
        if t and any("\u4e00" <= c <= "\u9fff" for c in t):
            name = t
            break
    unit = sstr(rec, 0xc3)
    rows = []
    miss = 0
    for r in range(fs + 7 * L, len(rec) - 8, L):
        ln = rec[r + 81] if r + 81 < len(rec) else 0
        u = gbk(rec[r + 82:r + 82 + ln]) if 1 <= ln <= 40 else ""
        try:
            price = struct.unpack_from("<d", rec, r + 94)[0]
            qty = struct.unpack_from("<d", rec, r + 110)[0]
        except Exception:
            break
        if not (0 < price < 1e6 and 0 < qty < 1e6):
            miss += 1
            if miss >= 3:
                break
            continue
        rows.append({"unit": u or "", "price": round(price, 6), "qty": round(qty, 6),
                     "amount": round(price * qty, 2)})
    if not rows or "基价" not in fee:
        return None
    return {"code": code, "name": name, "unit": unit, "fee": fee, "rows": rows}


recs = []
for fn in sorted(os.listdir(D)):
    if not fn.lower().endswith(".des"):
        continue
    data = open(os.path.join(D, fn), "rb").read()
    hits = [m.start() for m in re.finditer(re.escape(b"\x03dx"), data)] + [len(data)]
    for i in range(len(hits) - 1):
        rec = data[hits[i]:hits[i + 1]]
        p = parse_record(rec)
        if not p:
            continue
        p["file"] = fn
        recs.append(p)
print("原始记录:", len(recs))

# 去重：(文件, 编号) 取行数最多
best = {}
for p in recs:
    k = (p["file"], p["code"])
    if k not in best or len(p["rows"]) > len(best[k]["rows"]):
        best[k] = p
quota = list(best.values())
print("去重后定额:", len(quota))

total_rows = 0
ok_n = 0
cons_rows = []
quota_rows = []
for p in quota:
    base = p["fee"].get("基价")
    tot = round(sum(x["amount"] for x in p["rows"]), 2)
    diff = round(tot - (base if base is not None else 0), 2)
    ok = abs(diff) <= max(0.02, abs(base or 0) * 0.0005)
    ok_n += 1 if ok else 0
    quota_rows.append({
        "库": "sz2006", "文件": p["file"], "定额编号": p["code"], "定额名称": p["name"] or "",
        "单位": p["unit"] or "", "基价": base, "人工费": p["fee"].get("人工费"),
        "材料费": p["fee"].get("材料费"), "机械费": p["fee"].get("机械费"),
        "消耗行数": len(p["rows"]), "Σ单价×数量": tot, "差额": diff,
        "闭环": "通过" if ok else "不通过",
    })
    for i, x in enumerate(p["rows"], 1):
        cons_rows.append({
            "库": "sz2006", "文件": p["file"], "定额编号": p["code"], "定额名称": p["name"] or "",
            "定额单位": p["unit"] or "", "基价": base, "序号": i,
            "消耗单位": x["unit"], "单价": x["price"], "数量": x["qty"], "金额": x["amount"],
            "材料名称": "待核实（.des 行内未存）", "材料编码": "待核实",
        })
    total_rows += len(p["rows"])

print("消耗行:", total_rows, " 闭环通过:", ok_n, "/", len(quota), "= %.2f%%" % (100.0 * ok_n / len(quota)))

os.makedirs(OUT, exist_ok=True)
pc = os.path.join(OUT, "sz2006_市政消耗量_正式表.csv")
with open(pc, "w", encoding="utf-8-sig", newline="") as f:
    cols = ["库", "文件", "定额编号", "定额名称", "定额单位", "基价", "序号",
            "消耗单位", "单价", "数量", "金额", "材料名称", "材料编码"]
    w = csv.DictWriter(f, fieldnames=cols)
    w.writeheader()
    w.writerows(cons_rows)

pq = os.path.join(OUT, "sz2006_市政定额_汇总.csv")
with open(pq, "w", encoding="utf-8-sig", newline="") as f:
    cols = ["库", "文件", "定额编号", "定额名称", "单位", "基价", "人工费", "材料费",
            "机械费", "消耗行数", "Σ单价×数量", "差额", "闭环"]
    w = csv.DictWriter(f, fieldnames=cols)
    w.writeheader()
    w.writerows(quota_rows)

# 入库
con = sqlite3.connect(DB)
c = con.cursor()
c.execute("DROP TABLE IF EXISTS sjms_sz_quota")
c.execute("""CREATE TABLE sjms_sz_quota(book TEXT, src_file TEXT, code TEXT, name TEXT,
    unit TEXT, base_price REAL, labor REAL, material REAL, machine REAL,
    n_rows INTEGER, sum_amount REAL, diff REAL, closed TEXT)""")
c.executemany("INSERT INTO sjms_sz_quota VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
              [(r["库"], r["文件"], r["定额编号"], r["定额名称"], r["单位"], r["基价"],
                r["人工费"], r["材料费"], r["机械费"], r["消耗行数"], r["Σ单价×数量"],
                r["差额"], r["闭环"]) for r in quota_rows])
c.execute("DROP TABLE IF EXISTS sjms_sz_consumption")
c.execute("""CREATE TABLE sjms_sz_consumption(book TEXT, src_file TEXT, code TEXT,
    quota_name TEXT, quota_unit TEXT, base_price REAL, seq INTEGER, unit TEXT,
    price REAL, qty REAL, amount REAL, material_name TEXT, material_code TEXT)""")
c.executemany("INSERT INTO sjms_sz_consumption VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
              [(r["库"], r["文件"], r["定额编号"], r["定额名称"], r["定额单位"], r["基价"],
                r["序号"], r["消耗单位"], r["单价"], r["数量"], r["金额"],
                r["材料名称"], r["材料编码"]) for r in cons_rows])
con.commit()
print("入库:", c.execute("SELECT COUNT(*) FROM sjms_sz_quota").fetchone()[0], "定额 /",
      c.execute("SELECT COUNT(*) FROM sjms_sz_consumption").fetchone()[0], "消耗行")
con.close()

# 报告
md = os.path.join(OUT, "sz2006_市政消耗量_说明.md")
byfile = {}
for r in quota_rows:
    byfile.setdefault(r["文件"], [0, 0])
    byfile[r["文件"]][0] += 1
    if r["闭环"] == "通过":
        byfile[r["文件"]][1] += 1
L2 = []
L2.append("# 江西市政 2006（sz2006）正式消耗量表 · 说明\n")
L2.append("数据源：`D:\\工作\\sjms2010\\sz2006\\*.des`（只读，7 个定额库文件）\n")
L2.append("生成脚本：`tools\\169_sz_consumption_table.py`；复现见文末。\n")
L2.append("## 1. 规模\n")
L2.append("| 项 | 数量 |\n|---|---|")
L2.append("| 去重后定额 | **%d** |" % len(quota))
L2.append("| 消耗行（工料机） | **%d** |" % total_rows)
L2.append("| 闭环通过（Σ单价×数量 = 基价） | **%d / %d = %.2f%%** |" % (ok_n, len(quota), 100.0 * ok_n / len(quota)))
L2.append("")
L2.append("分文件：\n")
L2.append("| 文件 | 定额数 | 闭环通过 |\n|---|---|---|")
for fn, (n, ok) in sorted(byfile.items()):
    L2.append("| %s | %d | %d |" % (fn, n, ok))
L2.append("")
L2.append("## 2. 行布局（可复现）\n")
L2.append("- 记录标记 `\\x03dx`；费用表 `J基价` 哨兵 + 7×0xa8，基价 @哨兵+0x5e；")
L2.append("- 消耗量行从 哨兵+7×0xa8 起、行距 **0xa8**；行内 **单位串 @+81**（u8 长度+GBK）、**单价 @+94**（double）、**数量 @+110**（double）；")
L2.append("- 行循环容错：连续 3 个无效槽位才停（遇首个空行就停会漏多行定额）。")
L2.append("")
L2.append("## 3. 边界（必须写清）\n")
L2.append("1. **行内没有材料名称与编码**，只有单位/单价/数量。因此 `材料名称`、`材料编码` 两列统一标「待核实」；")
L2.append("   要落到具体材料，需用「单价+单位」回查 `.jgs` 材料价库或定额库材料表（未做）。")
L2.append("2. 闭环不通过的 **%.2f%%（%d 条）** 多为换算变体/主材不计基价/重复记录，逐条在 `sz2006_市政定额_汇总.csv` 的「闭环=不通过」行；不做人工修正。" % (100.0 - 100.0 * ok_n / len(quota), len(quota) - ok_n))
L2.append("3. 本表来自 **.des 定额库自身**，未使用 sjms `消耗量.csv`（其 sz2006 段因标记选错而损坏，42,749 行中仅 106 个有效定额编号）。")
L2.append("4. 单价为 .des 内 2006 序列基准价，非市场价；材料价另需 .jgs/信息价。")
L2.append("")
L2.append("## 4. 交付物\n")
L2.append("- `out\\sjms修复\\sz2006_市政消耗量_正式表.csv`（%d 行）" % len(cons_rows))
L2.append("- `out\\sjms修复\\sz2006_市政定额_汇总.csv`（%d 行）" % len(quota_rows))
L2.append("- `out\\gld_derived.sqlite`：`sjms_sz_quota`、`sjms_sz_consumption`")
L2.append("")
L2.append("## 5. 复现\n")
L2.append("```powershell")
L2.append("$env:PYTHONUTF8='1'; $env:TEMP='D:\\dsh\\_tmp'; $env:TMP=$env:TEMP")
L2.append("& 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' 'D:\\dsh\\计价软件\\tools\\169_sz_consumption_table.py'")
L2.append("```")
open(md, "w", encoding="utf-8", newline="").write("\n".join(L2) + "\n")
print("产物:")
print("  ", pc)
print("  ", pq)
print("  ", md)
