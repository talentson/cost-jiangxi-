# -*- coding: utf-8 -*-
"""用 std17（2017 房建 A 级条目表）回填 quota_2017_full 的名称/单位。

匹配规则（保守，双条件）：
1) 基价相等（±0.01）；
2) std17 的「定额编号串」里出现我们的编号（如我们的 1-39 出现在 "1-39、1-40" 中）。
   两个条件同时满足才回填，避免基价撞车误配。
"""
from __future__ import annotations

import os
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")


def main() -> int:
    con = sqlite3.connect(DB)
    try:
        std: dict[float, list[tuple[set[str], str, str]]] = {}
        for code, name, unit, base in con.execute(
                "SELECT 定额编号, 名称, 单位, ifnull(基价,0) FROM std17_item_v2"):
            if not base:
                continue
            codes = {x.strip() for x in re.split(r"[、,，;；\s]+", str(code or "")) if x.strip()}
            std.setdefault(round(float(base), 2), []).append((codes, name or "", unit or ""))
        rows = con.execute(
            "SELECT rowid, 编号, 名称, 单位, 基价 FROM quota_2017_full").fetchall()
        filled = 0
        for rid, no, name, unit, base in rows:
            cands = std.get(round(float(base or 0), 2))
            if not cands:
                continue
            for codes, sname, sunit in cands:
                if str(no) in codes and len(sname) >= 3:
                    con.execute(
                        "UPDATE quota_2017_full SET 名称=?, 单位=COALESCE(NULLIF(?, ''), 单位), "
                        "来源=来源||'+std17名称' WHERE rowid=?", (sname, sunit, rid))
                    filled += 1
                    break
        con.commit()
        n_ok = con.execute("""
            SELECT COUNT(*) FROM quota_2017_full
            WHERE length(trim(名称)) >= 4 AND 名称 NOT LIKE '定额%' AND 名称 NOT LIKE '项目%'
        """).fetchone()[0]
        total = con.execute("SELECT COUNT(*) FROM quota_2017_full").fetchone()[0]
    finally:
        con.close()
    print("回填 %d 条；名称可用 %d/%d（%.1f%%）" % (filled, n_ok, total, 100.0 * n_ok / max(total, 1)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
