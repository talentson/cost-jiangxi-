# -*- coding: utf-8 -*-
"""把已归档原件（控制价 PDF / 竞价文件 docx）作为台账条目落库，标「原件已归档」。"""
from __future__ import annotations

import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
import importlib.util

spec = importlib.util.spec_from_file_location("fa", os.path.join(HERE, "fetch_attachments.py"))
fa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fa)

ROOT = fa.ROOT
BASE = os.path.join(ROOT, "造价资料采集-江西")
IDX = os.path.join(BASE, "02_官方抓取", "attachments.jsonl")
DATA = os.path.join(BASE, "data.jsonl")


def main() -> int:
    if not os.path.isfile(IDX):
        print("无附件索引")
        return 1
    rows = [json.loads(l) for l in open(DATA, encoding="utf-8") if l.strip()]
    known = {str(r.get("项目名称")) for r in rows}
    added = 0
    for line in open(IDX, encoding="utf-8"):
        try:
            a = json.loads(line)
        except json.JSONDecodeError:
            continue
        path = a.get("path", "")
        if not os.path.isfile(path):
            continue
        try:
            info = fa.parse_docx(path) if path.lower().endswith(".docx") else fa.parse_pdf(path)
        except Exception:
            info = {}
        amt = info.get("budget") or info.get("total") or ""
        name = a.get("name", "").replace("_控制价", "").replace("_竞价文件", "")
        if name in known:
            continue
        rows.append({
            "地区": a.get("region", "景德镇市"), "年份": a.get("year", ""),
            "项目类型": "政府采购/竞价（小额工程）",
            "项目名称": name, "建设单位": "", "发布时间": "",
            "招标控制价(元)": str(amt) if amt else "",
            "资料类型": "控制价原件" if a.get("kind") == "控制价" else "竞价文件原件",
            "来源渠道": "江西省政府采购电子卖场（原件归档）",
            "链接": a.get("url", ""), "附件情况": "原件已下载",
            "备注": "清单/控制价见原件：%s" % os.path.relpath(path, BASE),
            "原件": "已归档", "原件路径": os.path.relpath(path, BASE),
        })
        known.add(name)
        added += 1
    with open(DATA, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("新增原件条目 %d，台账 %d 条" % (added, len(rows)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
