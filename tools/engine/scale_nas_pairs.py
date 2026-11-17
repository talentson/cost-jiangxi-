# -*- coding: utf-8 -*-
"""批量：NAS 计价书 → 清单→定额配对（受保护 xls 先经 LibreOffice 转 xlsx）。

用法：
  python tools/engine/scale_nas_pairs.py --limit 40 --out out/bill_quota_map_nas.csv
只读 NAS；本地产物落 _tmp/nas_books 与 _tmp/nas_xlsx（可删）。
"""
from __future__ import annotations

import argparse
import csv
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
if WS not in sys.path:
    sys.path.insert(0, WS)

from tools.engine.extract_nas_pairs import pairs_from_book  # noqa: E402

NAS = r"\\DXP4800-3B0F\personal_folder\工作空间\工程"
SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.exe"
NAME_HINT = ("建筑工程", "装饰工程", "安装工程", "市政工程", "土建工程")


def collect(limit: int) -> list[str]:
    found = []
    for dp, dns, fns in os.walk(NAS):
        dns[:] = [d for d in dns if d not in ("$RECYCLE.BIN", "System Volume Information")]
        for fn in fns:
            if not fn.lower().endswith((".xls", ".xlsx")):
                continue
            if not any(h in fn for h in NAME_HINT):
                continue
            found.append(os.path.join(dp, fn))
            if len(found) >= limit * 4:
                return found
    return found


def convert(src: str, outdir: str) -> str | None:
    # 不同工程目录常出现同名书（建筑工程.xls），产物名必须带源路径哈希，否则互相覆盖/命中缓存
    import hashlib
    import threading

    tag = hashlib.sha1(src.encode("utf-8")).hexdigest()[:8]
    base = os.path.splitext(os.path.basename(src))[0] + "_" + tag
    dst = os.path.join(outdir, base + ".xlsx")
    if os.path.exists(dst):
        return dst
    tmp = os.path.join(outdir, "_src_" + base + os.path.splitext(src)[1])
    shutil.copy2(src, tmp)
    # 每线程独立 LibreOffice 用户配置，否则并发会互相锁住 UserInstallation
    profile = os.path.join(outdir, "_lo_profile_%d" % threading.get_ident())
    try:
        subprocess.run(
            [SOFFICE, "-env:UserInstallation=file:///%s" % profile.replace("\\", "/"),
             "--headless", "--convert-to", "xlsx", "--outdir", outdir, tmp],
            capture_output=True, timeout=180,
        )
    except Exception as e:  # noqa: BLE001
        print("convert fail", base, e)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    # soffice 用"源文件名"命名产物；源是 _src_<base>.xls，产物就是 _src_<base>.xlsx
    alt = os.path.join(outdir, "_src_" + base + ".xlsx")
    if not os.path.exists(dst) and os.path.exists(alt):
        os.replace(alt, dst)
    return dst if os.path.exists(dst) else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--out", default=os.path.join(WS, "out", "bill_quota_map_nas.csv"))
    args = ap.parse_args()

    books_dir = os.path.join(WS, "_tmp", "nas_books")
    xlsx_dir = os.path.join(WS, "_tmp", "nas_xlsx")
    os.makedirs(books_dir, exist_ok=True)
    os.makedirs(xlsx_dir, exist_ok=True)

    cands = collect(args.limit)
    print("候选书:", len(cands))
    rows = []
    seen = set()
    done = 0
    for src in cands:
        if done >= args.limit:
            break
        xlsx = convert(src, xlsx_dir)
        if not xlsx:
            continue
        try:
            pairs = pairs_from_book(xlsx)
        except Exception as e:  # noqa: BLE001
            print("parse fail", os.path.basename(src), str(e)[:60])
            continue
        for bill, quota, name, qty in pairs:
            key = (bill, quota)
            if key in seen:
                continue
            seen.add(key)
            rows.append([bill, quota, name, str(qty), os.path.basename(src)])
        done += 1
        if done % 5 == 0:
            print(f"  已处理 {done} 本，累计配对 {len(rows)}")

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["清单编码", "定额编号", "定额名称", "含量", "来源文件"])
        w.writerows(rows)
    print("书数:", done, "去重配对:", len(rows), "->", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
