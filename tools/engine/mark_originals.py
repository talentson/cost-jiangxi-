# -*- coding: utf-8 -*-
"""把已下载原件回填到台账：命中项目标「原件已归档」并记路径。"""
from __future__ import annotations

import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
BASE = os.path.join(ROOT, "造价资料采集-江西")
DATA = os.path.join(BASE, "data.jsonl")
IDX = os.path.join(BASE, "02_官方抓取", "attachments.jsonl")


def key(s: str) -> str:
    return re.sub(r"[\s（）()_\-—、，,。·]", "", str(s or ""))[:10]


def main() -> int:
    atts = []
    if os.path.isfile(IDX):
        for l in open(IDX, encoding="utf-8"):
            try:
                atts.append(json.loads(l))
            except json.JSONDecodeError:
                continue
    rows = [json.loads(l) for l in open(DATA, encoding="utf-8") if l.strip()]
    hit = 0
    for r in rows:
        k = key(r.get("项目名称"))
        for a in atts:
            if not k or len(k) < 4:
                continue
            if k[:8] in key(a.get("name")) or key(a.get("name"))[:8] in k:
                r["原件"] = "已归档"
                r["原件路径"] = os.path.relpath(a["path"], BASE)
                hit += 1
                break
    with open(DATA, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("台账 %d 条，标记原件 %d 条（附件库 %d 个）" % (len(rows), hit, len(atts)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
