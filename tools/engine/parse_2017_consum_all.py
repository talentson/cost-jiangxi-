# -*- coding: utf-8 -*-
"""批量重建 2017 消耗量：逐册跑 parse_2017_consum，断点续跑（按书+页记录已完成）。"""
from __future__ import annotations

import glob
import os
import sqlite3
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")
STD = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                   "standards", "jiangxi2017")
CN = {"第一册": "一", "第二册": "二", "第三册": "三", "第四册": "四", "第五册": "五", "第六册": "六",
      "第七册": "七", "第八册": "八", "第九册": "九", "第十册": "十", "第十一册": "十一", "第十二册": "十二"}


def targets() -> list[tuple[str, str]]:
    out = []
    for f in glob.glob(os.path.join(STD, "*.pdf")):
        b = os.path.basename(f)
        if "市政工程消耗量定额" in b:
            vol = next((v for k, v in CN.items() if k in b), "")
            out.append((os.path.basename(f), "市政%s" % vol))
        elif "房屋建筑" in b:
            out.append((os.path.basename(f), "房建"))
        elif "通用安装工程消耗量定额" in b:
            vol = next((v for k, v in CN.items() if k in b), "")
            out.append((os.path.basename(f), "安装%s" % vol))
    return sorted(out)


def main() -> int:
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    total = 0
    for pat, book in targets():
        if only and only not in book:
            continue
        cmd = [sys.executable, "-B", "-X", "utf8", os.path.join(HERE, "parse_2017_consum.py"),
               "--pattern", pat, "--book", book, "--start", "1", "--pages", "100000"]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        tail = (r.stdout or "").strip().splitlines()[-2:] or [""]
        print("%-10s %s" % (book, " | ".join(t.strip() for t in tail)[:110]), flush=True)
        con = sqlite3.connect(DB)
        n = con.execute("SELECT COUNT(*) FROM quota_consum_2017 WHERE 书=?", (book,)).fetchone()[0]
        con.close()
        total += n
    print("累计消耗量记录 %d" % total)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
