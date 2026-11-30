# -*- coding: utf-8 -*-
"""成套完整性报表：每个项目已拿到哪些资料（控制价/工程量清单/单价分析/其他附件）。"""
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
IDX = os.path.join(BASE, "02_官方抓取", "attachments.jsonl")
OUT = os.path.join(BASE, "00_清单", "成套完整性报表.xlsx")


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
        key = (a.get("region"), a.get("year"), a.get("name"))
        if key in seen:
            continue
        seen.add(key)
        rows.append(a)
    # 按项目聚合（name 里带项目名 + 附件名）
    proj: dict[str, dict] = {}
    for a in rows:
        nm = str(a.get("name") or "")
        m = re.match(r"^(.+?)_(.+)$", nm.replace("_附件", "|附件"))
        base = nm.split("_")[0]
        g = proj.setdefault(base, {"项目": base, "地区": a.get("region"), "年份": a.get("year"),
                                   "控制价": 0, "工程量清单": 0, "竞价文件": 0, "其他附件": 0,
                                   "总附件": 0, "文件": []})
        kind = a.get("kind") or "其他附件"
        g[kind] = g.get(kind, 0) + 1
        g["总附件"] += 1
        g["文件"].append(os.path.basename(a.get("path", ""))[:40])

    out = []
    for g in proj.values():
        has_c = "有" if g.get("控制价") else "缺"
        has_b = "有" if g.get("工程量清单") else "缺"
        score = (1 if g.get("控制价") else 0) + (1 if g.get("工程量清单") else 0)
        out.append({"项目": g["项目"], "地区": g["地区"], "年份": g["年份"],
                    "控制价": has_c, "工程量清单": has_b,
                    "竞价文件": g.get("竞价文件", 0), "其他附件": g.get("其他附件", 0),
                    "总附件": g["总附件"], "成套度": "%d/2" % score,
                    "文件示例": "；".join(g["文件"][:3])})
    out.sort(key=lambda x: (-int(x["成套度"][0]), -x["总附件"]))
    from openpyxl import Workbook
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from tools.engine.cost_collect import _sheet
    wb = Workbook()
    wb.remove(wb.active)
    _sheet(wb, "成套完整性", out,
           ["项目", "地区", "年份", "控制价", "工程量清单", "竞价文件", "其他附件",
            "总附件", "成套度", "文件示例"])
    wb.save(OUT)
    full = sum(1 for x in out if x["成套度"] == "2/2")
    print("项目 %d 个｜控制价+清单齐全 %d｜附件 %d 个 → %s"
          % (len(out), full, sum(x["总附件"] for x in out), OUT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
