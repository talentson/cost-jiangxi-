# -*- coding: utf-8 -*-
"""表-05 出件引用表：13 本 JSON/PDF sha8 + 关键行核对（只读）。

Chief 2026-11-14 要求：出件必须能贴**逐本指纹**，不能只给结论。
同时核对「生石灰」这类**本批存在但不进合计**的行，避免把“金额没变”归因成“本批没这种材料”。
"""
import glob
import hashlib
import io
import json
import os
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJ = os.path.join(WS, "out", "projects", "real")


def sha8(p):
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()[:8].upper()


def main():
    fs = [p for p in sorted(glob.glob(os.path.join(
        PROJ, "白改黑-*", "out", "表-05_主要材料及价差_*.json")))
        if not any(k in os.path.basename(p) for k in ("验证", "待批"))]
    print("%-14s %-9s %-9s %-6s %-10s %s"
          % ("本", "JSON", "PDF", "可算", "CITY价差", "生石灰行(状态/不进合计原因)"))
    for p in fs:
        d = json.load(io.open(p, encoding="utf-8"))
        pdf = p[:-5] + ".pdf"
        city = (d.get("分口径价差合计") or {}).get("CITY_市本级") or "-"
        sl = [r for r in d.get("行") or [] if "生石灰" in str(r.get("name"))]
        note = "；".join("%s/%s" % (r.get("status"), str(r.get("reason"))[:26]) for r in sl) or "无此行"
        print("%-14s %-9s %-9s %-6s %-10s %s"
              % (d["工程"].replace("白改黑-", ""), sha8(p),
                 sha8(pdf) if os.path.isfile(pdf) else "—",
                 d.get("可算行"), city, note[:44]))
    print("\n复现：python tools\\real\\list_t05_fingerprints.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
