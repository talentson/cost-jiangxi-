# -*- coding: utf-8 -*-
"""官方平台全量翻页采集（按区县码），本地按分类过滤，落 pool.jsonl。

接口只支持 xiaqucode 过滤（categorynum/wd 无效），故按区县翻页后本地筛：
保留 categorynum 前缀 002001/002002/002003（房建市政/交通/水利）及标题含招标控制价/中标结果者。
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("cj", os.path.join(HERE, "collect_jdz.py"))
cj = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cj)

ROOT = cj.ROOT
POOL = os.path.join(ROOT, "造价资料采集-江西", "02_官方抓取", "pool.jsonl")
KEEP_PREFIX = ("002001", "002002", "002003", "002013")
ENG_KW = ("工程", "施工", "建设", "改造", "道路", "管网", "水利", "公路", "房建", "市政",
          "园林", "装修", "装饰", "桥梁", "水库", "污水", "排水", "老旧小区")
ACT_KW = ("招标", "中标", "采购", "结果", "控制价", "公示", "公告")


def harvest(max_pages: int = 60, rn: int = 50, page_from: int = 0) -> dict:
    os.makedirs(os.path.dirname(POOL), exist_ok=True)
    seen: set[str] = set()
    if os.path.isfile(POOL):
        for line in open(POOL, encoding="utf-8"):
            try:
                seen.add(json.loads(line).get("infoid", ""))
            except json.JSONDecodeError:
                continue
    added = 0
    fh = open(POOL, "a", encoding="utf-8")
    for code, rname in cj.REGIONS.items():
        empty = 0
        for pn in range(page_from, page_from + max_pages):
            try:
                recs = cj.query(code, "", "", "", pn * rn, rn)   # 空 cat，仅按区县
            except Exception as exc:
                print("  失败", rname, pn, str(exc)[:50], flush=True)
                break
            if not recs:
                empty += 1
                if empty >= 2:
                    break
                continue
            empty = 0
            for r in recs:
                infoid = r.get("infoid") or ""
                cat = str(r.get("categorynum") or "")
                title = r.get("title") or ""
                if not infoid or infoid in seen:
                    continue
                is_eng = (cat.startswith(KEEP_PREFIX)
                          or (any(k in title for k in ENG_KW) and any(k in title for k in ACT_KW)))
                if not is_eng:
                    continue
                seen.add(infoid)
                fh.write(json.dumps({
                    "地区代码": code, "地区": rname, "分类代码": cat,
                    "资料类型": r.get("categoryname") or "",
                    "项目名称": title.strip("[] "), "发布时间": (r.get("webdate") or "")[:10],
                    "来源渠道": "江西省公共资源交易平台（官方）",
                    "链接": cj.HOST + (r.get("linkurl") or ""), "infoid": infoid,
                    "区县": r.get("xiaquname") or "",
                }, ensure_ascii=False) + "\n")
                added += 1
            fh.flush()
        print("  %-8s 累计新增 %d" % (rname, added), flush=True)
    fh.close()
    return {"added": added, "pool_total": len(seen), "pool": POOL}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=40)
    ap.add_argument("--from", dest="page_from", type=int, default=0)
    a = ap.parse_args()
    print(harvest(a.pages, page_from=a.page_from))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
