# -*- coding: utf-8 -*-
"""查 电/水/柴油 命中行与池内可用性（DB 正被数据侧重写，结论以当次为准）。"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
sys.path.insert(0, os.path.join(WS, "tools", "reports"))

import info_price as IP  # noqa: E402
import gen_material_diff as G  # noqa: E402

ip = IP.InfoPrice()
print("db rows", ip.n_rows, "periods", len(ip.periods()))
for nm, sp, un in (("电", "", "kW·h"), ("水", "", "m3"), ("柴油", "0#", "kg")):
    g = ip.lookup("2021-06", nm, sp, un, "景德镇", scopes=("CITY", "PROVINCE"))
    row = g.get("row") or {}
    print("%-4s -> %-8s %-14s seq=%s page=%s name=%s usable=%s | %s" % (
        nm, g.get("price"), g.get("price_scope"), row.get("seq"), row.get("page"),
        row.get("name"), row.get("usable"), (g.get("matched_by") or g.get("reason") or "")[:50]))

plan = G.build(db=os.path.join(WS, "out", "projects", "real", "白改黑-合盛路", "project.db"),
               ver="v2", period="2021-06", ip=ip, city="景德镇",
               scopes=("CITY", "PROVINCE"))
plan.update(G.match_stats(plan))
c = [r["name"] for r in plan["可算"] if str(r.get("info_scope") or "").startswith("CITY_")]
p = [r["name"] for r in plan["可算"] if not str(r.get("info_scope") or "").startswith("CITY_")]
print("可算 %d -> CITY %d / PROV %d" % (len(plan["可算"]), len(c), len(p)))
print("统计", {k: plan[k] for k in ("需计价行", "已匹配行", "未匹配行", "本表匹配率")})
for r in plan["rows"]:
    if r["name"] in ("水", "电", "柴油"):
        print("  %-4s %-10s %-9s %s" % (r["name"], r["status"], r.get("info_price"),
                                        str(r.get("reason"))[:60]))
