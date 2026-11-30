# -*- coding: utf-8 -*-
"""江西省公共资源交易平台 · 景德镇造价资料批量采集（官方接口）。

接口：/XZinterface/rest/esinteligentsearch/getFullTextDataNew（POST JSON）
按区县码 + 分类 + 年份区间分页抓取，落 JSONL，并可解析详情页的控制价/中标价。

用法：
    python tools/engine/collect_jdz.py --test            # 小样本自检
    python tools/engine/collect_jdz.py --run --years 2016-2025
    python tools/engine/collect_jdz.py --detail          # 抓详情补字段
"""
from __future__ import annotations

import argparse
import json
import os
import re
import ssl
import sys
import time
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
BASE = os.path.join(ROOT, "造价资料采集-江西")
RAW = os.path.join(BASE, "02_官方抓取")
POOL = os.path.join(RAW, "pool.jsonl")
API = "https://ggzy.jiangxi.gov.cn/XZinterface/rest/esinteligentsearch/getFullTextDataNew"
HOST = "https://ggzy.jiangxi.gov.cn"

REGIONS = {"360200": "景德镇市本级", "360202": "昌江区", "360203": "珠山区",
           "360222": "浮梁县", "360281": "乐平市"}
CATS = {"002001001": "招标公告", "002001004": "中标候选人公示", "002001005": "中标结果公示",
        "002003001": "水利招标公告", "002003004": "水利候选人", "002003005": "水利中标结果"}


def _ctx():
    ctx = ssl.create_default_context()
    ctx.options |= getattr(ssl, "OP_LEGACY_SERVER_CONNECT", 0x4)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _post(body: dict) -> dict:
    req = urllib.request.Request(
        API, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0",
                 "Referer": HOST + "/jyxx/002001/trade.html"})
    raw = urllib.request.urlopen(req, timeout=30, context=_ctx()).read().decode("utf-8", "replace")
    return json.loads(raw)


def _cond(field: str, value: str) -> dict:
    return {"fieldName": field, "equal": value, "notEqual": None, "equalList": None,
            "notEqualList": None, "isLike": False, "isLikeList": None}


def query(region: str, cat: str, sdt: str, edt: str, pn: int = 0, rn: int = 50) -> list[dict]:
    body = {"token": "", "pn": pn, "rn": rn, "sdt": sdt, "edt": edt, "wd": "", "inc_wd": "",
            "exc_wd": "", "fields": "", "cnum": cat, "sort": "", "ssort": "", "cl": 200,
            "terminal": "", "condition": [_cond("xiaqucode", region)], "time": "",
            "highlights": "", "statistics": "", "unionCondition": [], "accuracy": "",
            "noParticiple": "0", "searchRange": ""}
    d = _post(body)
    return (d.get("result") or {}).get("records") or []


def run(years: str, rn: int = 50, max_pages: int = 40) -> dict:
    os.makedirs(RAW, exist_ok=True)
    y0, y1 = (years.split("-") + [years])[:2]
    sdt, edt = "%s-01-01" % y0, "%s-12-31" % (y1 or y0)
    seen: set[str] = set()
    if os.path.isfile(POOL):
        for line in open(POOL, encoding="utf-8"):
            try:
                seen.add(json.loads(line).get("infoid", ""))
            except json.JSONDecodeError:
                continue
    added = 0
    with open(POOL, "a", encoding="utf-8") as fh:
        for code, rname in REGIONS.items():
            for cat, cname in CATS.items():
                empty = 0
                for pn in range(max_pages):
                    try:
                        recs = query(code, cat, sdt, edt, pn * rn, rn)
                    except Exception as exc:
                        print("  查询失败", rname, cname, pn, str(exc)[:60], flush=True)
                        break
                    if not recs:
                        empty += 1
                        if empty >= 2:
                            break
                        continue
                    empty = 0
                    for r in recs:
                        infoid = r.get("infoid") or ""
                        if not infoid or infoid in seen:
                            continue
                        seen.add(infoid)
                        fh.write(json.dumps({
                            "地区代码": code, "地区": rname,
                            "分类代码": cat, "资料类型": cname,
                            "项目名称": (r.get("title") or "").strip("[] "),
                            "发布时间": (r.get("webdate") or "")[:10],
                            "来源渠道": "江西省公共资源交易平台（官方）",
                            "链接": HOST + (r.get("linkurl") or ""),
                            "infoid": infoid,
                            "区县": r.get("xiaquname") or "",
                            "摘要": (r.get("content") or "")[:200],
                        }, ensure_ascii=False) + "\n")
                        added += 1
                    fh.flush()
                print("  %-8s %-10s 累计 %d" % (rname, cname, added), flush=True)
    return {"added": added, "total": len(seen), "pool": POOL}


def detail(limit: int = 200) -> dict:
    """抓详情页，解析招标控制价/中标价/建设单位。"""
    if not os.path.isfile(POOL):
        return {"error": "先 --run"}
    rows = [json.loads(l) for l in open(POOL, encoding="utf-8") if l.strip()]
    done_path = os.path.join(RAW, "detail.jsonl")
    done = set()
    if os.path.isfile(done_path):
        for line in open(done_path, encoding="utf-8"):
            try:
                done.add(json.loads(line).get("infoid"))
            except json.JSONDecodeError:
                continue
    todo = [r for r in rows if r["infoid"] not in done][:limit]
    num = re.compile(r"([\d,]+\.\d{2})\s*元")
    filled = 0
    with open(done_path, "a", encoding="utf-8") as fh:
        for r in todo:
            try:
                req = urllib.request.Request(r["链接"], headers={"User-Agent": "Mozilla/5.0"})
                html = urllib.request.urlopen(req, timeout=25, context=_ctx()).read().decode("utf-8", "replace")
            except Exception:
                continue
            text = re.sub(r"<[^>]+>", " ", html)
            text = re.sub(r"\s+", " ", text)
            ctrl = ""
            m = re.search(r"招标控制价\s*[:：]?\s*([\d,]+\.?\d*)", text)
            if m:
                ctrl = m.group(1).replace(",", "")
            win = ""
            m = re.search(r"中标价\s*[:：]?\s*([\d,]+\.?\d*)", text)
            if m:
                win = m.group(1).replace(",", "")
            owner = ""
            m = re.search(r"招标人\s*[|｜]?\s*([^\s|｜]{4,30})", text)
            if m:
                owner = m.group(1)
            fh.write(json.dumps({"infoid": r["infoid"], "项目名称": r["项目名称"],
                                 "招标控制价": ctrl, "中标价": win, "招标人": owner,
                                 "链接": r["链接"]}, ensure_ascii=False) + "\n")
            filled += 1
            if filled % 20 == 0:
                fh.flush()
                print("  详情 %d/%d" % (filled, len(todo)), flush=True)
    return {"detail_added": filled, "pending": len(rows) - len(done) - filled}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--detail", action="store_true")
    ap.add_argument("--years", default="2016-2025")
    ap.add_argument("--limit", type=int, default=200)
    a = ap.parse_args()
    if a.run:
        print("run", run(a.years))
    if a.detail:
        print("detail", detail(a.limit))
    if not (a.run or a.detail):
        print("sample", query("360200", "002001005", "2024-01-01", "2024-12-31", 0, 3))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
