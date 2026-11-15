# -*- coding: utf-8 -*-
"""表-05 批次留底（重出前先备份，保证新旧并列有「旧」的一侧）。

备份到 `out\\projects\\real\\白改黑-*\\out\\_变体\\<tag>\\`，并写一份 manifest：
本名 / JSON sha8 / PDF sha8 / mtime / 可算 / L0 / unit_src 值形态。
同名文件已存在则**不覆盖**（备份不该被后来的重跑改写）。

用法：
  python tools\\real\\backup_t05_batch.py --tag 过滤前
  python tools\\real\\backup_t05_batch.py --tag 过滤前 --manifest out\\real\\表05_留底_过滤前.csv
"""
import argparse
import collections
import csv
import glob
import hashlib
import io
import json
import os
import re
import shutil
import sys
import time

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJ = os.path.join(WS, "out", "projects", "real")


def sha8(p):
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()[:8].upper()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="过滤前")
    ap.add_argument("--manifest", default=os.path.join(
        WS, "out", "real", "表05_留底_%s.csv" % time.strftime("%Y%m%d")))
    a = ap.parse_args()

    fs = [p for p in sorted(glob.glob(os.path.join(
        PROJ, "白改黑-*", "out", "表-05_主要材料及价差_*.json")))
        if not any(k in os.path.basename(p) for k in ("验证", "待批"))]
    if not fs:
        print("素材缺失：out\\projects\\real\\白改黑-*\\out\\表-05_*.json")
        return 2

    rows = []
    for p in fs:
        bdir = os.path.join(os.path.dirname(p), "_变体", a.tag)
        os.makedirs(bdir, exist_ok=True)
        dst = os.path.join(bdir, os.path.basename(p))
        copied = False
        if not os.path.isfile(dst):
            shutil.copy2(p, dst)
            copied = True
        d = json.load(io.open(p, encoding="utf-8"))
        ok = [r for r in d.get("行") or []
              if str(r.get("status") or "").startswith("可算")]
        l0 = sum(1 for r in ok if str(r.get("source_id") or "").strip()
                 and re.search(r"p\d+", str(r.get("source_line") or "")))
        form = collections.Counter(
            "null" if r.get("unit_src") is None
            else ("空串" if not str(r.get("unit_src")).strip() else str(r["unit_src"]))
            for r in [x for x in d.get("行") or []])
        pdf = p[:-5] + ".pdf"
        rows.append({"本": os.path.basename(p)[len("表-05_主要材料及价差_"):-5],
                     "JSON": sha8(p), "PDF": sha8(pdf) if os.path.isfile(pdf) else "",
                     "mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(p))),
                     "可算": len(ok), "L0": l0,
                     "全表_换算": form.get("换算", 0), "全表_原值": form.get("原值", 0),
                     "全表_null": form.get("null", 0), "全表_空串": form.get("空串", 0),
                     "备份": ("新复制" if copied else "已存在未覆盖"),
                     "备份路径": os.path.relpath(dst, WS)})

    os.makedirs(os.path.dirname(a.manifest), exist_ok=True)
    with open(a.manifest, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    print("%-12s %-9s %-9s %-5s %-5s %s" % ("本", "JSON", "PDF", "可算", "L0", "全表(换算/原值/null/空串)"))
    for r in rows:
        print("%-12s %-9s %-9s %-5d %-5d %d/%d/%d/%d  %s"
              % (r["本"], r["JSON"], r["PDF"] or "—", r["可算"], r["L0"],
                 r["全表_换算"], r["全表_原值"], r["全表_null"], r["全表_空串"], r["备份"]))
    print("\n本数=%d 可算=%d L0=%d null=%d 空串=%d"
          % (len(rows), sum(r["可算"] for r in rows), sum(r["L0"] for r in rows),
             sum(r["全表_null"] for r in rows), sum(r["全表_空串"] for r in rows)))
    print("MANIFEST=%s" % a.manifest)
    print("BACKUP_T05=PASS tag=%s" % a.tag)
    return 0


if __name__ == "__main__":
    sys.exit(main())
