# -*- coding: utf-8 -*-
"""按月 × 区县 精确采集（官方接口的 time 过滤有效）。

接口只认 xiaqucode + time；分类由客户端筛（categorynum 前缀 002001/002002/002003/002013）。
断点续跑：已完成「区县+月」记入 progress 表。
"""
from __future__ import annotations

import argparse
import calendar
import importlib.util
import json
import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("cj", os.path.join(HERE, "collect_jdz.py"))
cj = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cj)

ROOT = cj.ROOT
RAW = os.path.join(ROOT, "造价资料采集-江西", "02_官方抓取")
POOL = os.path.join(RAW, "pool_v2.jsonl")
PROG = os.path.join(RAW, "progress.sqlite")
REGIONS = {"360203": "珠山区", "360202": "昌江区", "360222": "浮梁县",
           "360281": "乐平市", "360201": "景德镇市本级", "360299": "景德镇市（其他）"}
KEEP = ("002001", "002002", "002003", "002013")


def _con():
    os.makedirs(RAW, exist_ok=True)
    con = sqlite3.connect(PROG)
    con.execute("CREATE TABLE IF NOT EXISTS done(region TEXT, ym TEXT, n INT, PRIMARY KEY(region,ym))")
    return con


def query_month(region: str, y: int, m: int, rn: int = 100) -> list[dict]:
    last = calendar.monthrange(y, m)[1]
    body = {"token": "", "pn": 0, "rn": rn, "sdt": "", "edt": "", "wd": "", "inc_wd": "",
            "exc_wd": "", "fields": "", "cnum": "", "sort": '{"webdate":"0","id":"0"}',
            "ssort": "", "cl": 200, "terminal": "",
            "condition": [{"fieldName": "xiaqucode", "equal": region, "notEqual": None,
                           "equalList": None, "notEqualList": None, "isLike": False,
                           "isLikeList": None}],
            "time": [{"fieldName": "webdate",
                      "startTime": "%04d-%02d-01 00:00:00" % (y, m),
                      "endTime": "%04d-%02d-%02d 23:59:59" % (y, m, last)}],
            "highlights": "", "statistics": "", "unionCondition": [], "accuracy": "",
            "noParticiple": "0", "searchRange": ""}
    d = cj._post(body)
    return (d.get("result") or {}).get("records") or []


def run(y0: int, y1: int, m0: int = 1, m1: int = 12) -> dict:
    con = _con()
    done = {(r[0], r[1]) for r in con.execute("SELECT region, ym FROM done")}
    added = scanned = 0
    fh = open(POOL, "a", encoding="utf-8")
    for code, rname in REGIONS.items():
        for y in range(y0, y1 + 1):
            for m in range(1, 13):
                if y == y0 and m < m0:
                    continue
                if y == y1 and m > m1:
                    continue
                ym = "%04d-%02d" % (y, m)
                if (code, ym) in done:
                    continue
                try:
                    recs = query_month(code, y, m)
                except Exception as exc:
                    print("  失败", rname, ym, str(exc)[:40], flush=True)
                    continue
                scanned += len(recs)
                kept = []
                for r in recs:
                    cat = str(r.get("categorynum") or "")
                    if not cat.startswith(KEEP):
                        continue
                    kept.append({
                        "地区代码": code, "地区": rname, "分类代码": cat,
                        "资料类型": r.get("categoryname") or "",
                        "项目名称": (r.get("title") or "").strip("[] "),
                        "发布时间": (r.get("webdate") or "")[:10],
                        "来源渠道": "江西省公共资源交易平台（官方）",
                        "链接": cj.HOST + (r.get("linkurl") or ""),
                        "infoid": r.get("infoid") or "",
                    })
                for k in kept:
                    fh.write(json.dumps(k, ensure_ascii=False) + "\n")
                fh.flush()
                con.execute("INSERT OR REPLACE INTO done VALUES (?,?,?)", (code, ym, len(kept)))
                con.commit()
                added += len(kept)
                if kept:
                    print("  %-8s %s 命中 %d" % (rname, ym, len(kept)), flush=True)
        print("%s 完成，累计命中 %d（扫描 %d 条）" % (rname, added, scanned), flush=True)
    fh.close()
    con.close()
    return {"kept": added, "scanned": scanned, "pool": POOL}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--y0", type=int, default=2016)
    ap.add_argument("--y1", type=int, default=2026)
    a = ap.parse_args()
    print(run(a.y0, a.y1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
