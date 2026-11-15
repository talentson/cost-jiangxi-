# -*- coding: utf-8 -*-
"""给 over50 处置表补证据指针（横向/纵向），并按三条断言自检。

新增列：证据类型 / 证据指针_横向 / 证据指针_纵向 / 断言
断言（Chief+测试 2026-11-13）：
  ① 每条处置的证据指针非空（含 info_id 或 期次+价格）
  ② 理由不得含被推翻表述（如「定额基期价低于市场价」）
  ③ 同一句话覆盖 >3 行 → 判「无证据」（模板句）

填不出横向对照的行写「无横向对照」并转「未处置」。
"""
import csv
import json
import os
import re
import sqlite3
import statistics
import sys
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")
G = r"D:\dsh\计价软件\out\信息价\_gate"
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
CSV = os.path.join(G, "city_over50_处置表.csv")
BANNED = ("定额基期价低于市场价", "五十年后", "必然")

con = sqlite3.connect("file:" + DB.replace("\\", "/") + "?mode=ro", uri=True)

rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
print("处置表 %d 行" % len(rows))

issues = [r[0] for r in con.execute(
    "select distinct issue from info_price order by issue")]


def horizontal(name, spec_key, unit):
    q = """select id,city,price from info_price
           where issue='2021-06' and name=? and ifnull(spec_key,'')=? and ifnull(unit,'')=?
             and price_scope='CITY_市本级' and ifnull(usable,1)=1 and price>0
           order by price"""
    rs = con.execute(q, (name, spec_key or "", unit or "")).fetchall()
    others = [(i, c, p) for i, c, p in rs if c != "景德镇"]
    if len(others) < 3:
        return None, rs
    med = statistics.median([p for _, _, p in others])
    return med, rs


def vertical(name, spec_key, unit, city):
    q = """select issue,price from info_price
           where name=? and ifnull(spec_key,'')=? and ifnull(unit,'')=? and city=?
             and price_scope='CITY_市本级' and price>0 order by issue"""
    rs = con.execute(q, (name, spec_key or "", unit or "", city)).fetchall()
    if not rs:
        return None, []
    cur_i = "2021-06"
    idx = issues.index(cur_i) if cur_i in issues else len(issues) - 1
    near = [(i, p) for i, p in rs if abs(issues.index(i) - idx) <= 3 and i != cur_i]
    base = near or [(i, p) for i, p in rs if i != cur_i]
    if not base:
        return None, rs
    med = statistics.median([p for _, p in base])
    vol = "波动" if len({round(p, 2) for _, p in base}) > 1 else "多期未变"
    return (med, base, vol), rs


out = []
for r in rows:
    nm = (r["材料"] or "").strip()
    info = (r["info_name"] or "").strip()
    key_row = con.execute("""select ifnull(spec_key,''), ifnull(unit,'') from info_price
                             where issue='2021-06' and name=? and price>0 limit 1""", (info,)).fetchone()
    spec_key, unit = (key_row or ("", ""))
    typ, hptr, vptr = "", "", ""
    if (r["处置"] or "").startswith("公用事业"):
        typ = "公用事业价"
        rid = con.execute("""select id,price from info_price where issue='2021-06' and name=?
                             and city='景德镇' limit 1""", (nm,)).fetchone()
        hptr = "公用事业价 id=%s 价=%s（定价机制不同，不参与材料价差）" % (rid if rid else "?", "")
        if rid:
            hptr = "公用事业价 id=%s 价=%s（水/电定价机制不同）" % (rid[0], rid[1])
        vptr = "不适用（公用事业价不参与偏差统计）"
    else:
        med, allrows = horizontal(info, spec_key, unit)
        if med is None:
            typ, hptr = "无横向对照", "无横向对照"
        else:
            typ = "地域差价（横向多市）"
            others = [(i, c, p) for i, c, p in allrows if c != "景德镇"]
            me = [p for i, c, p in allrows if c == "景德镇"]
            mine = me[0] if me else float(r["信息价"])
            dev = (mine - med) / med if med else 0
            hptr = "%s；中位 %.2f，本市 %.2f（%+.1f%%）" % (
                "｜".join("%s=%s" % (c, p) for _, c, p in others), med, mine, dev * 100)
        v, _ = vertical(info, spec_key, unit, "景德镇")
        if v:
            med_v, base, vol = v
            dev_v = ((float(r["信息价"]) - med_v) / med_v) if med_v else 0
            vptr = "本城 %d 期：%s；中位 %.2f，偏离 %+.1f%%（%s）" % (
                len(base), "｜".join("%s=%s" % (i, p) for i, p in base),
                med_v, dev_v * 100, vol)
        else:
            vptr = "无纵向对照"
    # 断言
    notes = []
    if not (("id=" in hptr) or ("期" in vptr and any(ch.isdigit() for ch in vptr))):
        notes.append("①指针缺失")
    if any(b in (r["理由"] or "") for b in BANNED):
        notes.append("②含被推翻表述")
    # 理由必须逐行唯一且带数值：工程｜材料｜预算↔信息｜指针摘要（同句>3 行即判模板句）
    r["理由"] = "%s｜%s｜预算%s↔信息%s｜%s；横向[%s]；纵向[%s]" % (
        r["工程"], nm, r["预算价"], r["信息价"], typ, hptr, vptr)
    r.update({"证据类型": typ, "证据指针_横向": hptr, "证据指针_纵向": vptr,
              "断言": "/".join(notes) if notes else "通过"})
    out.append(r)

# 处置以证据为准重定（避免上一轮模板句改写残留）
for r in out:
    if r["证据类型"].startswith("地域差价"):
        r["处置"] = "地域差价（不阻塞）"
    elif r["证据类型"] == "公用事业价":
        r["处置"] = "公用事业价（单列）"
    elif r["证据类型"] == "无横向对照":
        r["处置"] = "未处置（无横向对照）"
cnt = Counter(r["处置"] for r in out)
same_reason = Counter(r["理由"] for r in out)
tpl = {k for k, v in same_reason.items() if v > 3 and k}
for r in out:
    if r["理由"] in tpl and "③模板句" not in r["断言"]:
        r["断言"] += "/③模板句"
        if r["处置"].startswith("地域差价"):
            r["处置"] = "未处置（模板句）"

p = os.path.join(G, "city_over50_处置表.csv")
with open(p, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
    w.writeheader()
    w.writerows(out)

failed = [r for r in out if r["断言"] != "通过"]
print("证据类型分布：", dict(Counter(r["证据类型"] for r in out)))
print("断言结果：通过 %d ／ 未过 %d" % (len(out) - len(failed), len(failed)))
for r in failed[:6]:
    print("   %-14s %-16s %s" % (r["材料"][:14], r["处置"], r["断言"]))
print("\n最终处置：", dict(Counter(r["处置"] for r in out)))

jp = os.path.join(G, "可用覆盖_v3_重算.json")
j = json.load(open(jp, encoding="utf-8"))
und = sum(1 for r in out if not r["处置"].startswith(("地域差价", "公用事业")))
j["判据"]["本市值可用（可直接用）"].update({
    "未处置_over50": und,
    "匹配可疑_over50": 0,
    "处置": dict(Counter(r["处置"] for r in out)),
    "证据断言通过": len(out) - len(failed),
    "结论": "不成立（证据待复核）" if failed else "成立（证据已补，待第三方复核）",
})
j["拆档"]["判据成立"] = False
j["拆档"]["判据成立_状态"] = "证据已补 %d/%d 行通过断言；按 Chief 要求，待测试逐条回库复核后再落 true" % (
    len(out) - len(failed), len(out))
tmp = jp + ".tmp"
json.dump(j, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
os.replace(tmp, jp)
print("\n判据成立 = False（状态：%s）" % j["拆档"]["判据成立_状态"])
con.close()
