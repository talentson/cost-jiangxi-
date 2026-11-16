# -*- coding: utf-8 -*-
"""核两件事（只读，不改库）：
① fee_result 是否可提供「相邻两行 total」——行数、id 序、total、created_at
② cost_split 六项 Σ 是否等于 unit_price 差（逐条自算，不靠眼算）
用法：python tools\\real\\proof_fee_rows.py
"""
import json
import os
import sqlite3
import sys
from decimal import Decimal

WS = r"D:\dsh\计价软件"
TARGETS = [
    os.path.join(WS, "out", "_验收", "W3_impact", "project.db"),
    os.path.join(WS, "out", "_验收", "W2_合成夹具", "project.db"),
]


def D(x):
    if x is None:
        return None
    s = str(x).strip()
    if s == "" or s.lower() in ("none", "null"):
        return None
    return Decimal(s)


def show(db):
    print("=" * 78)
    print("库：%s" % db)
    if not os.path.exists(db):
        print("  [不存在]")
        return
    con = sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)
    cols = [d[1] for d in con.execute("pragma table_info(fee_result)")]
    print("  fee_result 列：%s" % cols)
    rows = con.execute(
        "select id,regime,total,created_at,payload from fee_result order by id").fetchall()
    print("  fee_result 行数：%d" % len(rows))
    prev = None
    for rid, regime, total, ca, payload in rows:
        t = D(total)
        delta = None if (prev is None or t is None) else (t - prev)
        print("   id=%s regime=%s total=%s created_at=%s Δ(相邻)=%s"
              % (rid, regime, total, ca, delta))
        prev = t
        try:
            p = json.loads(payload or "{}")
        except Exception as e:
            print("     payload 解析失败：%s" % e)
            continue
        subs = p.get("items") or []
        for s in subs:
            cs = s.get("cost_split")
            ups = s.get("unit_price") or {}
            if isinstance(cs, dict):
                keys = ["人工", "材料", "机械", "管理费", "利润", "附加税"]
                deltas = [D((cs.get(k) or {}).get("delta")) for k in keys]
                if any(x is None for x in deltas):
                    print("     cost_split 有缺项：%s"
                          % {k: (cs.get(k) or {}).get("delta") for k in keys})
                    continue
                ssum = sum(deltas, Decimal("0"))
                b = D(ups.get("before"))
                a = D(ups.get("after"))
                du = None if (a is None or b is None) else (a - b)
                print("     %s %s  Σcost_split=%s  Δunit_price=%s  相等=%s  记录sum_delta=%s"
                      % (s.get("quota"), s.get("code"), ssum, du,
                         (du is not None and ssum == du), s.get("cost_split_sum_delta")))
                print("       明细：%s" % {k: str(D((cs.get(k) or {}).get("delta"))) for k in keys})
            elif cs is not None:
                print("     cost_split 类型异常：%s" % type(cs))
        tr = p.get("traces") or p.get("换算轨迹")
        if tr:
            print("     traces(%d)：%s" % (len(tr), json.dumps(tr, ensure_ascii=False)[:400]))
    # 日志与总造价的可归因性
    nlog = con.execute("select count(*),max(id) from operation_log").fetchone() \
        if con.execute("select count(*) from sqlite_master where name='operation_log'").fetchone()[0] else None
    print("  operation_log：%s" % (nlog,))
    print("  关联字段（fee_result 是否记当时日志 id）：%s"
          % [c for c in cols if "log" in c.lower()])
    con.close()


def main():
    for db in TARGETS:
        show(db)
    print("=" * 78)
    print("PROOF_FEE_ROWS=DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
