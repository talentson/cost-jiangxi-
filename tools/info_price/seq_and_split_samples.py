# -*- coding: utf-8 -*-
"""① 并词拆分五例自测（复用 audit_city_2023.split_cell）；② 序号定性样例各 3 条。"""
import re, sqlite3, sys
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
from audit_city_2023 import split_cell

CASES = [("150", "", "150"), ("150.00", "", "150.00"), ("m³150", "m³", "150"),
         ("t17100.00", "t", "17100.00"), ("15013%", "AMBIG", "")]
print("== 并词拆分五例（4 必过 + 1 必报歧义）==")
bad = 0
for t, eu, ev in CASES:
    u, v = split_cell(t)
    ok = (u == eu and v == ev)
    bad += 0 if ok else 1
    print("  %s %-12r → 单位=%-5r 价=%-10r（期望 %r / %r）" % ("PASS" if ok else "FAIL", t, u, v, eu, ev))
print("SPLIT_SELFTEST=%s" % ("PASS" if bad == 0 else "FAIL"))

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
cur = con.cursor()
RE_CN = re.compile(r"[\u4e00-\u9fa5]")

print("\n== 序号定性 A：seq_status=BAD 但 usable=1（其余三要素正常）==")
rows = [dict(r) for r in cur.execute("""select issue,page,seq,name,ifnull(spec,'') spec,unit,price
        from info_price where seq_status='BAD' and usable=1 and ifnull(hard_error,'')=''""")]
ok3 = [r for r in rows if RE_CN.search(r["name"] or "") and (r["unit"] or "").strip()
       and isinstance(r["price"], (int, float)) and r["price"] > 0]
print("  总 BAD 行 %d，其中「名称含中文+单位非空+价格正数」%d（%.1f%%）" % (len(rows), len(ok3), 100.0 * len(ok3) / max(1, len(rows))))
for r in ok3[:3]:
    print("   %-10s p%-4s 序号=%-6r 名称=%-18s 规格=%-10s 单位=%-4r 价=%s"
          % (r["issue"][:10], r["page"], r["seq"], r["name"][:18], r["spec"][:10], r["unit"], r["price"]))

print("\n== 序号定性 B：序号错列连带其他列（usable=0，原因=序号连带列错位）==")
bad_rows = [dict(r) for r in cur.execute("""select issue,page,seq,name,ifnull(spec,'') spec,unit,price
        from info_price where usable=0 and suspect_reason='序号连带列错位'""")]
print("  共 %d 行" % len(bad_rows))
for r in bad_rows[:3]:
    print("   %-10s p%-4s 序号=%-6r 名称=%-18s 规格=%-10s 单位=%-4r 价=%s"
          % (r["issue"][:10], r["page"], r["seq"], r["name"][:18], r["spec"][:10], r["unit"], r["price"]))
con.close()
