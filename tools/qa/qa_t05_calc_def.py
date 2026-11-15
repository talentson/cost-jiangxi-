# -*- coding: utf-8 -*-
"""核对「可算行」口径差：引擎报 115，我报 90。只读，不改任何产物。"""
import json, glob, os, hashlib, re, datetime

ROOT = r"D:\dsh\计价软件"
BOOKS = sorted(glob.glob(os.path.join(ROOT, "out", "projects", "real", "白改黑-*", "out", "表-05_主要材料及价差_*.json")))

tot_all = tot_calc = tot_sid = tot_sid_line = 0
per = []
for p in BOOKS:
    d = json.load(open(p, encoding="utf-8"))
    rows = d.get("行") or d.get("rows") or []
    n_all = len(rows); n_calc = 0; n_sid = 0; n_sid_line = 0
    for r in rows:
        price = r.get("信息价") if "信息价" in r else r.get("price")
        taken = bool(r.get("取价")) or bool(r.get("已取价")) or (price not in (None, ""))
        if taken and r.get("单位推断行") is not None:
            n_calc += 1
        sid = r.get("source_id")
        if str(sid).isdigit():
            n_sid += 1
            if re.search(r"p\d+", str(r.get("source_line") or "")):
                n_sid_line += 1
    name = os.path.basename(p).replace("表-05_主要材料及价差_", "").replace(".json", "")
    h = hashlib.sha256(open(p, "rb").read()).hexdigest()[:8]
    per.append((name, n_all, n_calc, n_sid, n_sid_line, h, os.path.getmtime(p)))
    tot_all += n_all; tot_calc += n_calc; tot_sid += n_sid; tot_sid_line += n_sid_line

print("本             总行  我可算  数字sid  sid+页码  sha8      mtime")
for name, a, c, s, sl, h, mt in per:
    print(f"{name:<14}{a:>5}{c:>8}{s:>8}{sl:>9}  {h}  {datetime.datetime.fromtimestamp(mt):%H:%M:%S}")
print(f"{'合计':<14}{tot_all:>5}{tot_calc:>8}{tot_sid:>8}{tot_sid_line:>9}")
print(f"\nT05_CALC_DEF 总行={tot_all} 我可算={tot_calc} 数字sid={tot_sid} sid+页码={tot_sid_line}")
