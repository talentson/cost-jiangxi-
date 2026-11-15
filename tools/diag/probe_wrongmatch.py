# -*- coding: utf-8 -*-
"""12 条可算的命中行逐条回查：命中行是什么、走哪个闸门、是否跨族。"""
r"""用途：命中行逐条回查——这条材料到底配到了哪一行、走哪个闸门、是否跨族。
2026-11-11 靠它证明「水泥/石屑/标准砖命中的是全省价，不是跨族错配」。
复现：python tools\diag\probe_wrongmatch.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "engine"))
sys.path.insert(0, os.path.join(HERE, "..", "reports"))

import info_price as IP  # noqa: E402
import gen_material_diff as G  # noqa: E402
import match_diag as MD  # noqa: E402

DB = os.path.join(HERE, "..", "..", "out", "projects", "real", "白改黑-合盛路", "project.db")
ip = IP.InfoPrice()
plan = G.build(db=DB, ver="v2", period="2021-06", ip=ip, city="景德镇",
               scopes=("CITY", "PROVINCE"))

print("%-22s %-6s %-9s %-11s %-9s %-24s %-16s %s" % (
    "项目材料", "单位", "信息价", "价差", "页码", "命中行名称", "命中行规格/单位", "匹配路径"))
for r in plan["可算"]:
    print("%-22s %-6s %-9s %-11s %-9s %-24s %-16s %s" % (
        r["name"], r["unit"], r["info_price"], r["diff_price"], r.get("info_page") or "-",
        (r.get("info_name") or "?"), "%s / %s" % (r.get("info_spec") or "-",
                                                  r.get("info_unit") or "-"),
        (r.get("matched_by") or "")[:60]))

print("\n-- 池内是否真有这三类材料 --")
con = ip._con()
for kw in ("水泥", "石屑", "砖", "砼", "碎石"):
    n = con.execute(
        "select count(*) from info_price where issue='2021-06' and city='景德镇' "
        "and price_scope like 'CITY%' and name like ?", ("%" + kw + "%",)).fetchone()[0]
    names = [x[0] for x in con.execute(
        "select distinct name from info_price where issue='2021-06' and city='景德镇' "
        "and price_scope like 'CITY%' and name like ? limit 8", ("%" + kw + "%",))]
    print("  %-4s %2d 行 %s" % (kw, n, names))
con.close()

print("\n-- 三条嫌疑材料单独 lookup（逐闸门）--")
for nm, sp, un in [("水泥 P.O 42.5", "", "t"), ("石屑", "", "m3"),
                   ("标准砖 240×115×53", "", "千块")]:
    g = ip.lookup("2021-06", nm, sp, un, "景德镇", scopes=("CITY", "PROVINCE"),
                  name_fuzzy=0.60)
    print("  %-20s -> %s | %s | %s" % (nm, g.get("price"),
                                       g.get("price_scope"), (g.get("matched_by") or g.get("reason"))[:110]))
    if g.get("row"):
        rr = g["row"]
        print("        命中行: seq=%s name=%s spec=%s unit=%s price=%s page=%s city=%s scope=%s" % (
            rr.get("seq"), rr.get("name"), rr.get("spec"), rr.get("unit"), rr.get("price"),
            rr.get("page"), rr.get("city"), rr.get("price_scope")))

print("\n-- 族分类入口 --")
for nm in ("水泥 P.O 42.5", "非泵送砼 C30", "碎石(综合)", "石屑", "标准砖 240×115×53",
           "砼侧石", "螺纹钢", "石油沥青(国产)"):
    try:
        print("  %-20s family=%s" % (nm, MD.classify(nm)))
    except Exception as e:
        print("  %-20s classify 不可用: %r" % (nm, e))
