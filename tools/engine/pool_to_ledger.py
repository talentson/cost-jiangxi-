# -*- coding: utf-8 -*-
"""把官方池中「有金额且属工程类」的条目并入采集台账（去重）。"""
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
POOL = os.path.join(BASE, "02_官方抓取", "pool_enriched.jsonl")
ENG = ("工程", "施工", "建设", "改造", "维修", "道路", "管网", "水利", "绿化", "装修", "装饰",
       "桥梁", "污水", "排水", "养护", "拆除", "新建")
DROP = ("货物", "设备采购", "软件", "家具", "医疗设备", "车辆", "保险", "服务采购")


def main() -> int:
    rows = [json.loads(l) for l in open(POOL, encoding="utf-8") if l.strip()]
    data = [json.loads(l) for l in open(DATA, encoding="utf-8") if l.strip()]
    have = {str(r.get("链接")) for r in data}
    added = []
    for r in rows:
        amt = r.get("成交金额") or r.get("预算金额") or r.get("招标控制价")
        title = str(r.get("项目名称") or "")
        if not amt or not any(k in title for k in ENG) or any(k in title for k in DROP):
            continue
        if r.get("链接") in have:
            continue
        nm = re.sub(r"^[^\[\]]*\]", "", title).strip()
        added.append({
            "地区": r.get("地区") or "景德镇市",
            "年份": (r.get("发布时间") or "")[:4],
            "项目类型": "政府采购工程",
            "项目名称": nm,
            "建设单位": r.get("招标人") or "",
            "发布时间": r.get("发布时间") or "",
            "招标控制价(元)": str(int(r["预算金额"])) if r.get("预算金额") else "",
            "资料类型": r.get("资料类型") or "采购公告",
            "来源渠道": "江西省公共资源交易平台（官方）",
            "链接": r.get("链接"),
            "附件情况": "官方页面公开",
            "备注": ("成交金额 %s" % int(r["成交金额"])) if r.get("成交金额") else "",
            "中标价(元)": str(int(r["成交金额"])) if r.get("成交金额") else "",
        })
        have.add(r.get("链接"))
    if added:
        with open(DATA, "a", encoding="utf-8") as fh:
            for r in added:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("并入 %d 条（池 %d 条 → 台账 %d 条）" % (len(added), len(rows), len(data) + len(added)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
