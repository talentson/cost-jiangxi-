# -*- coding: utf-8 -*-
"""调试：build() 里 5 条精确命中为何仍落 0 可算。逐行打印 status/reason。"""
r"""用途：build() 出「0 可算」或可算数突变时，逐行打印 status/reason 定位。
复现：python tools\diag\debug_build.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "engine"))
sys.path.insert(0, os.path.join(HERE, "..", "reports"))

import info_price as IP  # noqa: E402
import gen_material_diff as G  # noqa: E402

DB = r"out\projects\real\白改黑-合盛路\project.db"
ip = IP.InfoPrice()
print("db =", ip.path, "| rows", ip.n_rows, "| periods", len(ip.periods()))
print("warnings =", ip.warnings[:3])

plan = G.build(db=DB, ver="v2", period="2021-06", ip=ip, city="景德镇",
        scopes=("CITY", "PROVINCE"))
print("可算", len(plan["可算"]), "待核实", len(plan["待核实"]))
print("分口径", plan.get("分口径价差合计"))

WANT = ("碎石(综合)", "柴油", "电", "水", "中砂", "钢筋 HRB400以内φ12～18",
        "砂子(中粗砂)", "乳化沥青", "中粒式沥青混凝土")
rows = plan["可算"] + plan["待核实"]
for r in rows:
    if r["name"] in WANT:
        print("  %-24s %-8s -> %-8s status=%s" % (
            r["name"], r["unit"], r.get("info_price"), r.get("status")))
        print("       reason=%s" % (str(r.get("reason"))[:180]))
