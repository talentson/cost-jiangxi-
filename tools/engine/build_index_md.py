# -*- coding: utf-8 -*-
"""为原件库生成可导出的索引（Markdown）：按项目列文件、sha256、来源 URL、页数/金额。"""
from __future__ import annotations

import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
BASE = os.path.join(ROOT, "造价资料采集-江西")
IDX = os.path.join(BASE, "02_官方抓取", "attachments.jsonl")
OUT = os.path.join(BASE, "01_原始", "_索引.md")


def main() -> int:
    if not os.path.isfile(IDX):
        print("无附件索引")
        return 1
    rows = []
    seen = set()
    for line in open(IDX, encoding="utf-8"):
        try:
            a = json.loads(line)
        except json.JSONDecodeError:
            continue
        key = a.get("path")
        if key in seen:
            continue
        seen.add(key)
        rows.append(a)
    by_proj: dict[str, list] = {}
    for a in rows:
        proj = str(a.get("name") or "").split("_")[0]
        by_proj.setdefault(proj, []).append(a)
    lines = ["# 造价资料原件索引（景德镇）", "",
             "- 生成时间：自动", f"- 项目 {len(by_proj)} 个｜文件 {len(rows)} 个",
             "- 版权与来源：均为公开渠道下载（电子卖场 open-doc / 部门门户），仅本地研究使用", ""]
    for proj in sorted(by_proj):
        items = by_proj[proj]
        region = items[0].get("region", "")
        year = items[0].get("year", "")
        lines += ["## %s（%s %s）" % (proj, region, year), "",
                  "| 类型 | 文件 | 字节 | sha256(16) | 来源 |", "|---|---|---|---|---|"]
        for a in items:
            lines.append("| %s | %s | %d | `%s` | %s |"
                         % (a.get("kind", ""), os.path.basename(a.get("path", "")),
                            a.get("bytes", 0), a.get("sha256", ""), a.get("url", "")[:80]))
        lines.append("")
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("索引 %d 项目 / %d 文件 → %s" % (len(by_proj), len(rows), OUT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
