# -*- coding: utf-8 -*-
"""表-05 短名命中：用 source_id 反查信息价库（计价测试独立实现，2026-11-13）。

判据（与 MQ1 一致，写死在这里）：
  短名命中 = len(info_name) ≤ 2 且 info_name 是材料名的真子串 且 info_name ≠ 材料名
另外统计：有 source_id 的行数、反查成功/失败、失败行的 status 分布、除税一致性。

不读 Chief 的工具输出，自己连库算；跑完再跑他的工具交叉核对。
"""
import glob
import io
import json
import os
import sqlite3
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP

WS = r"D:\dsh\计价软件"
T05 = os.path.join(WS, "out", "projects", "real")
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
D = lambda x: Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def main():
    files = sorted(glob.glob(os.path.join(T05, "白改黑-*", "out", "表-05_主要材料及价差_*.json")))
    files = [p for p in files if "LIMITED验证" not in p and "通用性验证" not in p]
    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    n_sid = n_ok = n_miss = 0
    short_hits, miss_rows, tax_bad = [], [], []
    for p in files:
        d = json.load(io.open(p, encoding="utf-8"))
        road = os.path.basename(os.path.dirname(os.path.dirname(p))).replace("白改黑-", "")
        for r in d.get("行", []):
            sid = str(r.get("source_id") or "").strip()
            if not sid:
                continue
            n_sid += 1
            row = con.execute("select name,price,tax,page,seq,city from info_price where id=?",
                              (sid,)).fetchone()
            if not row:
                n_miss += 1
                miss_rows.append((road, sid, r.get("name"), r.get("status")))
                continue
            n_ok += 1
            info_name = str(row[0] or "").strip()
            mat = str(r.get("name") or "").strip()
            if len(info_name) <= 2 and info_name and info_name in mat and info_name != mat:
                short_hits.append((road, mat, info_name, row[1]))
            # 除税一致性（只对可算行）
            if (r.get("status") or "") == "可算" and r.get("info_price"):
                taxp = Decimal(str(row[2]).replace("%", "") or "0")
                excl = D(Decimal(str(row[1])) / (1 + taxp / 100))
                if abs(D(r["info_price"]) - excl) > Decimal("0.02"):
                    tax_bad.append((road, mat, r["info_price"], str(excl)))
    con.close()

    print("① 有 source_id 的命中行：%d；反查成功 %d；库里查不到 %d" % (n_sid, n_ok, n_miss))
    print("② 短名命中：%d 条%s" % (len(short_hits), ("：" + str(short_hits[:5])) if short_hits else ""))
    print("③ 除税不一致：%d 条%s" % (len(tax_bad), ("：" + str(tax_bad[:3])) if tax_bad else ""))
    if miss_rows:
        c = Counter(str(x[3]) for x in miss_rows)
        print("④ 查不到的行按 status：%s" % dict(c))
        ids = sorted({int(x[1]) for x in miss_rows if str(x[1]).isdigit()})
        print("   id 范围：%s–%s（%d 个不同 id）"
              % (ids[0] if ids else "-", ids[-1] if ids else "-", len(ids)))
        print("   样例：%s" % miss_rows[:5])
    print("\nSHORTNAME_VIA_SID=%s" % ("PASS" if not short_hits else "FAIL"))


if __name__ == "__main__":
    main()
