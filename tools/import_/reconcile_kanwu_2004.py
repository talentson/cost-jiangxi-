# -*- coding: utf-8 -*-
"""勘误表 × sjms_quota.quota 基价 全量对账（只读）。

判据：对每条「基价」且可自动比的勘误项，取「正」值（部位列里「基价」那一项的对应数），
与库内同编号的 基价 比：
  已勘误  库值 == 正
  未勘误  库值 == 误            ← 红：库还是勘误前的值
  第三值  既不等正也不等误        ← 需人工：可能多套/多值/编号撞
  库缺     库里没有这个编号

容差 0.005（金额两位）。
产物 out\\勘误_2004\\勘误对账.csv + 控制台汇总
"""
import csv
import io
import os
import sqlite3
import sys
from decimal import Decimal
from pathlib import Path

WS = Path(__file__).resolve().parents[2]
SRC = WS / "out" / "勘误_2004" / "勘误条目.csv"
SJ = WS / "out" / "sjms_quota.sqlite"
OUT = WS / "out" / "勘误_2004" / "勘误对账.csv"
TOL = Decimal("0.005")


def d(x):
    try:
        return Decimal(str(x).strip())
    except Exception:
        return None


def toks(s):
    import re
    return [t for t in re.split(r"[\s\u3000]+", (s or "").strip()) if t]


def main():
    if not SRC.is_file():
        print("FAIL 缺条目 CSV：%s（先跑 extract_kanwu_2004.py）" % SRC)
        return 2
    rows = list(csv.DictReader(io.open(SRC, encoding="utf-8-sig")))
    s = sqlite3.connect(SJ.as_uri() + "?mode=ro", uri=True)
    out, cnt = [], {}
    for r in rows:
        if r["类别"] != "基价" or r["可自动比"] != "是":
            continue
        parts = toks(r["部位"])
        wrong = toks(r["误"])
        right = toks(r["正"])
        if "基价" not in parts:
            continue
        k = parts.index("基价")
        if k >= len(wrong) or k >= len(right):
            continue
        w, rt = d(wrong[k]), d(right[k])
        code = r["定额编号"]
        if not code or w is None or rt is None:
            continue
        hits = s.execute("select 库, 基价 from quota where 编号=?", (code,)).fetchall()
        if not hits:
            verdict, detail = "库缺", "编号不在 quota"
        else:
            vals = [(lib, d(v)) for lib, v in hits]
            if any(v is not None and abs(v - rt) <= TOL for _, v in vals):
                verdict, detail = "已勘误", ""
            elif any(v is not None and abs(v - w) <= TOL for _, v in vals):
                verdict, detail = "未勘误", "库值 == 误"
            else:
                verdict = "第三值"
                detail = "库内=" + ";".join("%s:%s" % (lib, v) for lib, v in vals)
        cnt[verdict] = cnt.get(verdict, 0) + 1
        out.append({
            "sheet": r["sheet"], "源行号": r["源行号"], "页码": r["页码"],
            "定额编号": code, "误": str(w), "正": str(rt),
            "库命中数": len(hits), "判定": verdict, "说明": detail,
        })
    s.close()

    cols = ["sheet", "源行号", "页码", "定额编号", "误", "正", "库命中数", "判定", "说明"]
    with io.open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(out)

    print("对账条数 =", len(out))
    for k in ("已勘误", "未勘误", "第三值", "库缺"):
        print("  %-6s %d" % (k, cnt.get(k, 0)))
    print("OUT=%s" % OUT)
    bad = cnt.get("未勘误", 0) + cnt.get("第三值", 0) + cnt.get("库缺", 0)
    print("KANWU_2004_BASE_PRICE=%s" % ("PASS" if bad == 0 else "FAIL"))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    sys.exit(main())
