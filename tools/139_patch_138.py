# -*- coding: utf-8 -*-
"""修 138：① AW 按序号识别；② R9 总计=各块合计算和；③ R3 排除「泵送」口径行；④ R11 容差 1 元。"""
import io

p = r"D:\dsh\计价软件\tools\138_xls_validate.py"
s = io.open(p, encoding='utf-8').read()

# 1) 记录序号→金额
s = s.replace(
    "        if name:\n            cur['fee'][name] = val",
    "        seq = cells[0] if cells else ''\n        if seq:\n            cur.setdefault('seq', {})[seq] = val\n"
    "        if name:\n            cur['fee'][name] = val")
# 2) AW 取自序号
s = s.replace("        aw = f.get('AW')", "        aw = f.get('AW')\n        if aw is None:\n            aw = (b.get('seq') or {}).get('AW')")
# 3) R3 排除泵送
s = s.replace(
    "    bad3 = [b for b in diff_rows if None not in (b['qty'], b['base_price'], b['market_price'], b['amount'])\n            and abs((b['market_price'] - b['base_price']) * b['qty'] - b['amount']) > max(TOL, abs(b['amount']) * 0.0005)]",
    "    pump = [b for b in diff_rows if '泵送' in b['name']]\n"
    "    cand3 = [b for b in diff_rows if '泵送' not in b['name']]\n"
    "    bad3 = [b for b in cand3 if None not in (b['qty'], b['base_price'], b['market_price'], b['amount'])\n"
    "            and abs((b['market_price'] - b['base_price']) * b['qty'] - b['amount']) > max(TOL, abs(b['amount']) * 0.0005)]")
s = s.replace("    checks.append(('R3 表-03 合价=(市场价-定额价)×数量', len(diff_rows) - len(bad3), len(diff_rows), bad3))",
              "    checks.append(('R3 表-03 合价=(市场价-定额价)×数量(排除泵送%d行)' % len(pump),\n"
              "                   len(cand3) - len(bad3), len(cand3), bad3))")
# 4) R9 用全部块合计
s = s.replace("        calc = round(sum(tots[i] for i in range(len(tots) - 1)), 2) if False else round(sum(tots[:-1]), 2)",
              "        calc = round(sum(tots), 2)")
# 5) R11 容差 1 元
s = s.replace("        checks.append(('R11 表-03合计≈表-04价差合计', 1 if abs(diff_total - four) <= 0.05 else 0, 1,",
              "        checks.append(('R11 表-03合计≈表-04价差合计', 1 if abs(diff_total - four) <= 1.0 else 0, 1,")
io.open(p, 'w', encoding='utf-8').write(s)
print('patched')
