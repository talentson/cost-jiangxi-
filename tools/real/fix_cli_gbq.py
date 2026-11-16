# -*- coding: utf-8 -*-
"""cli.py：import-boq-xlsx 加 --fmt {xlsx,gbq-xls} / --file；gbq 分支复用 gbq_xls + gccp_xlsx.read_bill_rows。
不新建 CLI、不新建解析器。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()

# ① 解析器
old_p = '''    p = sub.add_parser("import-boq-xlsx", help="导入广联达导出 Excel（清单表）")
    p.add_argument("--dir", required=True)
    p.add_argument("--xlsx", required=True)'''
new_p = '''    p = sub.add_parser("import-boq-xlsx", help="导入广联达导出 Excel/GBQ4 导出件（清单表）")
    p.add_argument("--dir", required=True)
    p.add_argument("--xlsx", dest="xlsx", help="源文件（.xlsx 或 GBQ4 导出的 .xls）")
    p.add_argument("--file", dest="xlsx", help="--xlsx 的别名，便于按输入类型书写")
    p.add_argument("--fmt", default="xlsx", choices=["xlsx", "gbq-xls"],
                   help="xlsx=广联达报表；gbq-xls=GBQ4 导出的 BIFF8 .xls（零依赖自研解析）")'''
assert old_p in s
s = s.replace(old_p, new_p, 1)

# ② 入口：两路取 r（统一成 boq_xlsx.parse 的返回形状）
old_head = '''    if not os.path.exists(a.xlsx):
        raise SystemExit("文件不存在：%s" % a.xlsx)
    r = bx.parse(a.xlsx)'''
new_head = '''    if not a.xlsx:
        raise SystemExit("用法错：必须给 --xlsx 或 --file")
    if not os.path.exists(a.xlsx):
        raise SystemExit("文件不存在：%s" % a.xlsx)
    if getattr(a, "fmt", "xlsx") == "gbq-xls":
        r = _parse_gbq_xls(a.xlsx)
    else:
        r = bx.parse(a.xlsx)'''
assert old_head in s
s = s.replace(old_head, new_head, 1)

# ③ 适配层：GBQ4 .xls → 与 boq_xlsx.parse 同形状的 r
anchor = "def cmd_import_boq_xlsx(a):"
adapter = '''def _parse_gbq_xls(path):
    """GBQ4 导出 .xls → 与 engine/boq_xlsx.parse() 同形状的 r。

    解析复用（不重写）：
      tools/import_/gbq_xls.py     BIFF8 记录链 → cells → to_rows
      tools/import_/gccp_xlsx.py   read_bill_rows（表头定位＋分节＋编码判定，唯一实现）
    本函数只做「行列表 → boq 条目字典」这一层适配。
    """
    import importlib.util

    def _load(name, rel):
        spec = importlib.util.spec_from_file_location(name, os.path.join(WS, rel))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    gx = _load("gbq_xls", os.path.join("tools", "import_", "gbq_xls.py"))
    cx = _load("gccp_xlsx", os.path.join("tools", "import_", "gccp_xlsx.py"))
    cells = gx.read_xls(path)
    rows, nr, nc = gx.to_rows(cells)
    sections = cx.read_bill_rows(rows)

    boq, total, bad_price, bad_code = [], 0, 0, 0
    seq = 0
    for sec in sections:
        for b in sec.bills:
            seq += 1
            qty = b.qty
            price = b.price
            amount = b.amount
            amount_calc = (qty * price) if (qty is not None and price is not None) else None
            diff = None
            if amount is not None and amount_calc is not None and (amount or amount_calc):
                diff = amount - amount_calc
            code_ok = bool(cx.CODE_RE.match(b.code or ""))
            if not code_ok:
                bad_code += 1
            if not price:
                bad_price += 1
            total += amount or 0
            boq.append({"code": b.code, "name": b.name, "feature": b.feature,
                        "unit": b.unit, "qty": qty, "price": price, "amount": amount,
                        "amount_calc": amount_calc, "amount_diff": diff,
                        "code_ok": code_ok, "row": seq, "section": sec.name})
    return {"sheets": {"表-08": {"type": "清单表", "header_row": 0,
                                 "source": "gbq-xls", "rows": nr, "cols": nc}},
            "boq": boq,
            "checks": {"collect_sheets": ["表-08"], "bad_price_rows": bad_price,
                       "bad_code_rows": bad_code, "total_ok": len(boq) - bad_code,
                       "sum_amount": total},
            "summary": {"cells": len(cells), "rows": nr, "cols": nc,
                        "sections": [s.name for s in sections]},
            "aux": {}}


'''
assert anchor in s
s = s.replace(anchor, adapter + anchor, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s)
print('cli.py OK：--fmt/--file 与 _parse_gbq_xls 已加，AST 通过')
