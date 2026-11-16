# -*- coding: utf-8 -*-
"""① payload.items[].subs[] 写进 fee_result.payload（含 unit_price/amount/traces）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''    payload_items = [{"code": it["code"], "name": it["name"], "unit": it["unit"],
                      "qty": it["qty"], "unit_price": it["unit_price"] or "0",
                      "amount": it["amount"] or "0"} for it in r["items"]]'''
new = '''    # subs 必须落进 payload：精确判据（换算前后单价差）要有可读对象，
    # 不能靠“首次才打印”的 stdout 轨迹（2026-11-16 Chief 裁决）。
    def _sub_json(sb):
        return {"quota": sb.get("quota"), "content": sb.get("content"),
                "cvs": sb.get("cvs"),
                "unit_price": sb.get("unit_price"), "amount": sb.get("amount"),
                "traces": sb.get("traces") or []}

    payload_items = [{"code": it["code"], "name": it["name"], "unit": it["unit"],
                      "qty": it["qty"], "unit_price": it["unit_price"],
                      "amount": it["amount"],
                      "subs": [_sub_json(sb) for sb in (it.get("subs") or [])]}
                     for it in r["items"]]'''
assert old in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('payload.items[].subs[] 已写入')

# ② convert 文案 + price_unchanged
q = r'tools\cli.py'
t = open(q, encoding='utf-8-sig').read()
old2 = '''    print("OK convert item=%s cv=%s（%s → %s）"
          % (row["code"], a.cv, cv["source"], cv["rule"]))'''
new2 = '''    print("OK convert item=%s cv=%s（%s → %s）"
          % (row["code"], a.cv, cv["source"], cv["rule"]))
    print("  本命令只落换算实例，不重算单价；单价与合价请用 fee 重算后再看")
    _op_json(ok=True, action="convert", item=row["code"], cv=a.cv,
             quota=cv["quota"], rule=cv["rule"], price_unchanged=True,
             hint="单价未变属正常：convert 只写实例，fee 才重算")'''
assert old2 in t
t = t.replace(old2, new2, 1)
open(q, 'w', encoding='utf-8', newline='\n').write(t)
import ast; ast.parse(t); print('convert 文案与 price_unchanged 已加')
