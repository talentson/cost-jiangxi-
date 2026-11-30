# -*- coding: utf-8 -*-
"""按电子卖场项目编号（requisitionId）批量取附件。

路径：headless Edge 渲染公告详情页（SPA）→ 提取 open-doc 直链 → 下载归档 → 解析。
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
spec = importlib.util.spec_from_file_location("fa", os.path.join(HERE, "fetch_attachments.py"))
fa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fa)

ROOT = fa.ROOT
BASE = os.path.join(ROOT, "造价资料采集-江西")
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
URL = ("https://www.jxemall.com/luban/bidding/detail?type=BIDDING_INVITATION"
       "&requisitionId=%s&number=null")
PAIR = re.compile(
    r'href="(https?://lanyue\.jxemall\.com/jx-gov-open-doc/[^"]+?\.(?:pdf|docx?|xlsx?|zip))"'
    r'[^>]*>([^<]{0,90})<', re.I)


def render(rid: str, wait_ms: int = 9000) -> str:
    cmd = [EDGE, "--headless=new", "--disable-gpu", "--no-sandbox",
           "--virtual-time-budget=%d" % wait_ms, "--dump-dom", URL % rid]
    r = subprocess.run(cmd, capture_output=True, timeout=90)
    return (r.stdout or b"").decode("utf-8", "replace")


def run(ids: list[tuple[str, str, str, str]]) -> dict:
    total = 0
    for rid, region, year, name in ids:
        try:
            dom = render(rid)
        except Exception as exc:
            print("渲染失败", rid, type(exc).__name__)
            continue
        pairs, seen_l = [], set()
        for url, label in PAIR.findall(dom):
            if url in seen_l:
                continue
            seen_l.add(url)
            pairs.append((url, re.sub(r"\s+", "", label or "")[:40]))
        if not pairs:
            print("无附件", rid, name)
            continue
        got = 0
        for i, (link, label) in enumerate(pairs, 1):
            ext = os.path.splitext(link)[1].lower()
            low = label.lower()
            if "控制价" in label or "预算" in label or "限价" in label:
                kind = "控制价"
            elif "清单" in label:
                kind = "工程量清单"
            elif "竞价" in label or "商务" in label or "采购需求" in label:
                kind = "竞价文件"
            else:
                kind = "其他附件"
            safe = label or ("附件%d" % i)
            try:
                rec = fa.download(link, region, year, kind, "%s_%s" % (name, safe))
                if ext == ".pdf":
                    info = fa.parse_pdf(rec["path"])
                    print("   PDF %s | %d 页 | 控制价 %s | 表 %d"
                          % (os.path.basename(rec["path"])[:40], info["pages"],
                             info["total"] or "-", info["tables"]))
                else:
                    info = fa.parse_docx(rec["path"])
                    print("   DOC %s | 预算 %s" % (os.path.basename(rec["path"])[:40], info["budget"]))
                got += 1
                total += 1
            except Exception as exc:
                print("   下载失败", link[-40:], type(exc).__name__)
        print("%s | %s | 附件 %d 个" % (name, rid, got))
    return {"downloaded": total}


def main() -> int:
    ids = [
        ("62026101232550678", "景德镇市·乐平市", "2026", "乐平塔前镇农村厕所改造"),
        ("62025012390595232", "景德镇市·浮梁县", "2025", "浮梁鹅湖镇小源村二房里护塝"),
        ("62026101349127240", "景德镇市·浮梁县", "2026", "浮梁江村乡古潭古县展陈馆"),
        ("62026111707844507", "景德镇市·乐平市", "2026", "乐平塔前镇治源坞卫生环境治理"),
        ("62026092807077477", "景德镇市·浮梁县", "2026", "浮梁王港乡河源村道路拓宽"),
        ("62024121085885352", "景德镇市·浮梁县", "2024", "浮梁鹅湖镇小源村河坝护塝"),
        ("62025101599924304", "景德镇市·乐平市", "2025", "乐平森林消防队搬迁改造"),
        ("62026051968608894", "景德镇市·浮梁县", "2026", "浮梁蛟潭镇胡宅村护河坝"),
        ("62026042804031146", "景德镇市·昌江区", "2026", "昌江区丽阳镇余家村高压线下地"),
        ("62026042000730407", "景德镇市·昌江区", "2026", "昌江区丽阳镇芦源村道路整改"),
        ("62024030922456953", "景德镇市·乐平市", "2024", "乐平工业园区就业之家"),
        ("62026110950313688", "景德镇市·浮梁县", "2026", "浮梁湘湖镇东安幼儿园改造"),
        ("62026072787868921", "景德镇市·浮梁县", "2026", "浮梁鹅湖镇中心幼儿园室内装修"),
        ("62026070943609246", "景德镇市·乐平市", "2026", "乐平洪岩镇段家小学教学楼改造"),
        ("62023122879062883", "景德镇市·浮梁县", "2023", "浮梁仙槎学校教学综合楼改造"),
        ("62025071467103693", "景德镇市·乐平市", "2025", "乐平坑口小学综合楼劳动基地改造"),
        ("62026051923947466", "景德镇市·浮梁县", "2026", "浮梁黄龙湾小区围墙修复"),
        ("62026073134932747", "景德镇市·昌江区", "2026", "昌江区区城中心敬老院房屋维修"),
        ("62026061529061994", "景德镇市·浮梁县", "2026", "浮梁勒功村抽水泵房"),
    ]
    print(run(ids))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
