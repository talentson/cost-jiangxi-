# -*- coding: utf-8 -*-
"""批量：从 2017/2023 定额书 PDF 文本层取三费（按册跑，入库 quota_book_fee）。"""
from __future__ import annotations

import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

import subprocess

CN = {"第一册": "一", "第二册": "二", "第三册": "三", "第四册": "四", "第五册": "五",
      "第六册": "六", "第七册": "七", "第八册": "八", "第九册": "九", "第十册": "十",
      "第十一册": "十一", "第十二册": "十二"}
STD = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                   "standards", "jiangxi2017")
PY = sys.executable


def books() -> list[tuple[str, str, str]]:
    """(book, vol, glob pattern)"""
    out = []
    for f in glob.glob(os.path.join(STD, "*.pdf")):
        b = os.path.basename(f)
        if "市政工程" in b:
            vol = next((v for k, v in CN.items() if k in b), "")
            out.append(("市政", vol, os.path.basename(f)))
        elif "房屋建筑" in b:
            out.append(("房建", "", os.path.basename(f)))
        elif "园林绿化" in b and "2023" in b:
            out.append(("园林2023", "", os.path.basename(f)))
        elif "通用安装" in b:
            vol = next((v for k, v in CN.items() if k in b), "")
            out.append(("安装", vol, os.path.basename(f)))
    return out


def main() -> int:
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    total = ok = 0
    for book, vol, pat in books():
        if only and only not in pat:
            continue
        cmd = [PY, "-B", "-X", "utf8",
               os.path.join(os.path.dirname(os.path.abspath(__file__)), "parse_2017_fees.py"),
               "--pattern", pat, "--book", book, "--vol", vol or "-"]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        tail = (r.stdout or "").strip().splitlines()[-1:] or [""]
        print("%-8s %-4s %s" % (book, vol or "-", tail[0][:70]), flush=True)
        m = re.search(r"合计 (\d+) 条，校验通过 (\d+)", tail[0])
        if m:
            total += int(m.group(1))
            ok += int(m.group(2))
    print("总计 %d 条，校验通过 %d（%.0f%%）" % (total, ok, 100.0 * ok / max(total, 1)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
