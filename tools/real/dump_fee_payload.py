# -*- coding: utf-8 -*-
"""dump 两个夹具库 fee_result.payload 的顶层键与 items 里的 cost_split/traces（只读）。"""
import json
import os
import sqlite3
import sys
from decimal import Decimal

WS = r"D:\dsh\计价软件"
DBS = [os.path.join(WS, "out", "_验收", "W3_impact", "project.db"),
       os.path.join(WS, "out", "_验收", "W2_合成夹具", "project.db")]


def D(x):
    if x is None:
        return None
    s = str(x).strip()
    return None if s in ("", "None", "null") else Decimal(s)


for db in DBS:
    print("=" * 78)
    print(db)
    con = sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)
    for rid, payload in con.execute("select id,payload from fee_result order by id"):
        p = json.loads(payload or "{}")
        print(" id=%s 顶层键=%s" % (rid, sorted(p.keys())))
        items = p.get("items")
        print(" items=%s 类型=%s" % (len(items) if isinstance(items, list) else items, type(items).__name__))
        if isinstance(items, list):
            for it in items:
                print("  item 键=%s" % sorted(it.keys()))
                cs = it.get("cost_split")
                if isinstance(cs, dict):
                    s = sum((D((cs.get(k) or {}).get("delta")) or Decimal("0"))
                            for k in ["人工", "材料", "机械", "管理费", "利润", "附加税"])
                    print("   %s Σdelta=%s sum_delta字段=%s up=%s"
                          % (it.get("quota"), s, it.get("cost_split_sum_delta"), it.get("unit_price")))
                else:
                    print("   cost_split=%r" % (cs,))
                tr = it.get("traces")
                print("   traces=%s" % (json.dumps(tr, ensure_ascii=False)[:300] if tr else tr))
                break
    con.close()
print("=" * 78)
print("DUMP=DONE")
