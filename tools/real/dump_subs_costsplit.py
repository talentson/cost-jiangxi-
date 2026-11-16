# -*- coding: utf-8 -*-
"""在 items[].subs[] 层核 cost_split 与 traces 的原始形状，并自算 Σ六项（只读）。"""
import json
import os
import sqlite3
import sys
from decimal import Decimal

WS = r"D:\dsh\计价软件"
DBS = [os.path.join(WS, "out", "_验收", "W3_impact", "project.db"),
       os.path.join(WS, "out", "_验收", "W2_合成夹具", "project.db")]
KEYS = ["人工", "材料", "机械", "管理费", "利润", "附加税"]


def D(x):
    if x is None:
        return None
    s = str(x).strip()
    return None if s in ("", "None", "null") else Decimal(s)


bad = 0
for db in DBS:
    print("=" * 78)
    print(db)
    con = sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)
    for rid, payload in con.execute("select id,payload from fee_result order by id"):
        p = json.loads(payload or "{}")
        for it in (p.get("items") or []):
            print(" 清单 %s %s unit_price=%s" % (it.get("code"), it.get("name"), it.get("unit_price")))
            for sb in (it.get("subs") or []):
                print("  子目 %s 键=%s" % (sb.get("quota"), sorted(sb.keys())))
                cs = sb.get("cost_split")
                print("   cost_split 类型=%s" % type(cs).__name__)
                if isinstance(cs, dict):
                    ssum = Decimal("0")
                    miss = []
                    for k in KEYS:
                        dv = D((cs.get(k) or {}).get("delta"))
                        print("    %-4s before=%-10s after=%-10s delta=%s"
                              % (k, (cs.get(k) or {}).get("before"),
                                 (cs.get(k) or {}).get("after"), dv))
                        if dv is None:
                            miss.append(k)
                        else:
                            ssum += dv
                    print("   Σ六项=%s  sum_delta字段=%s  Σ==字段:%s 缺项=%s"
                          % (ssum, sb.get("cost_split_sum_delta"),
                             D(sb.get("cost_split_sum_delta")) == ssum, miss))
                    ups = sb.get("unit_price")
                    print("  子目 unit_price=%s" % (ups,))
                tr = sb.get("traces") or sb.get("换算轨迹")
                if tr:
                    print("   traces=%s" % json.dumps(tr, ensure_ascii=False)[:500])
                else:
                    print("   traces=%r（子目键里含 trace 的：%s）"
                          % (tr, [k for k in sb.keys() if "trace" in str(k).lower()]))
    con.close()
print("=" * 78)
print("SUBS_DUMP=DONE")
