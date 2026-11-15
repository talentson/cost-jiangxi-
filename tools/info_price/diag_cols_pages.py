# -*- coding: utf-8 -*-
"""逐页统计竖向分市页的产出行/缺单位/缺规格，用于定位列值缺失是源表还是解析。
用法：python diag_cols_pages.py <期> [页,页,...]"""
import importlib.util, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\tools\info_price\parse_info_price_ocr.py"
spec = importlib.util.spec_from_file_location("pip_ocr", P)
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

FILES = {1: r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第1期.ocr.jsonl",
         6: r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第6期.ocr.jsonl"}
issue = int(sys.argv[1])
per_page = m.load_blocks(FILES[issue])
pages = [int(x) for x in sys.argv[2].split(",")] if len(sys.argv) > 2 else sorted(per_page)
print("页  块数 13%块 旋转 行数 缺单位 缺规格 城市可解 待核实")
tot = Counter()
for pno in pages:
    blocks = per_page[pno]
    t13 = sum(1 for b in blocks if m.TAX_RE.match(b["text"].strip()))
    rot, isrot = m.rotate_blocks(blocks)
    rows = []
    m.parse_page_columns(rot, "x", pno, "x.pdf", rows, {"section": ""})
    mu = sum(1 for r in rows if not r["单位"])
    ms = sum(1 for r in rows if not r["规格型号"])
    ok_city = sum(1 for r in rows if r["城市"] != "分市·待核实")
    unk = len(rows) - ok_city
    tot["rows"] += len(rows); tot["mu"] += mu; tot["ms"] += ms; tot["unk"] += unk
    tot["b13"] += t13
    if len(rows) or t13:
        print("%4d %5d %5d %5s %5d %5d %5d %7d %5d" % (pno, len(blocks), t13, isrot, len(rows), mu, ms, ok_city, unk))
print("\n合计 rows=%d 缺单位=%d 缺规格=%d 待核实城市=%d 13%%块=%d 行/13%%=%.2f"
      % (tot["rows"], tot["mu"], tot["ms"], tot["unk"], tot["b13"],
         (tot["rows"] / tot["b13"]) if tot["b13"] else 0))
