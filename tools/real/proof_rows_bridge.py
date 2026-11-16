# -*- coding: utf-8 -*-
"""核 W4_两行取费 两行 payload 里 C/I/K 的取值路径与逐项闭合（只读）。"""
import json
import os
import sqlite3
import sys
from decimal import Decimal

DB = os.path.join(r"D:\dsh\计价软件", "out", "_验收", "W4_两行取费", "project.db")


def D(x):
    if x is None:
        return None
    s = str(x).strip().replace(",", "")
    return None if s in ("", "None", "null") else Decimal(s)


con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
rows = con.execute("select id,total,last_log_id,payload from fee_result "
                   "where last_log_id is not null order by id").fetchall()
print("参与判据的行（last_log_id 非空）：%d 条 %s"
      % (len(rows), [r[0] for r in rows]))
rows = rows[-2:]            # 只取最后两行：更早的行对「本次编辑」不是前后对
print("取最后两行：%s" % [r[0] for r in rows])
snaps = []
for rid, total, llid, payload in rows:
    p = json.loads(payload)
    print("=" * 70)
    print("id=%s total=%s last_log_id=%s" % (rid, total, llid))
    print("顶层有 C/I/K 键：%s" % {k: (k in p) for k in ("A", "B", "B1", "C", "I", "K", "O")})
    print("rows 条数=%d" % len(p.get("rows") or []))
    for r in (p.get("rows") or []):
        if isinstance(r, dict):
            print("   %s" % json.dumps(r, ensure_ascii=False))
        else:
            print("   tuple/list: %s" % (r,))
    snaps.append(p)
if len(snaps) == 2:
    b, a = snaps
    def g(p, code):
        for r in (p.get("rows") or []):
            if isinstance(r, dict):
                if str(r.get("费用代号")) == code:
                    return D(r.get("金额"))
            elif isinstance(r, (list, tuple)) and len(r) >= 3:
                if str(r[0]) == code:      # quota 模式是匿名三元列表 ['一','名称','金额']
                    return D(r[2])
            elif isinstance(r, (list, tuple)) and len(r) == 2:
                if str(r[0]) == code:
                    return D(r[1])
        return None
    print("=" * 70)
    print("逐项闭合（全部取自 rows 的记录值）：")
    tot = Decimal("0")
    for code, label in (("一", "ΔA"), ("二", "ΔB"), ("五", "ΔC"),
                        ("四", "ΔO"), ("九", "ΔI"), ("十一", "ΔK")):
        vb, va = g(b, code), g(a, code)
        dv = None if (vb is None or va is None) else (va - vb)
        if dv is not None:
            tot += dv
        print("  %-5s %-3s 前=%-12s 后=%-12s Δ=%s" % (code, label, vb, va, dv))
    dt = D(rows[1][1]) - D(rows[0][1])
    print("  Δtotal(两行文件值)=%s ｜ Σ逐项=%s ｜ 相等=%s" % (dt, tot, dt == tot))
con.close()
print("=" * 70)
print("ROWS_PATH_DONE")
