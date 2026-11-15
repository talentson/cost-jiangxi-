# -*- coding: utf-8 -*-
"""2021 期入库闸门（Chief 2026-11-11 定义的四条）：
  ① 漏页 ≤2 页（并列页码与原因）
  ② 缺单位 <3%、缺规格 <15%
  ③ 随机 20 行回原 PDF 页比对 ≥90%（本脚本产出待核对清单 + 裁图，人工/视觉判定后回填）
  ④ 行数 / 该期「13%」块数 ≥0.8
用法：python verify_ocr_issue.py <issue 2021-06> <csv> [--jsonl X] [--upright Y] [--sample-out DIR]
退出码：0=四条全过 / 1=有闸门未过 / 3=未验（缺产物）
"""
import argparse
import csv
import importlib.util
import json
import os
import random
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\tools\info_price\parse_info_price_ocr.py"
spec = importlib.util.spec_from_file_location("pip_ocr", P)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

WS = r"D:\dsh\计价软件"
BLOCKS = os.path.join(WS, "out", "信息价", "ocr2021_blocks")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("issue")
    ap.add_argument("csvp")
    ap.add_argument("--jsonl", default="")
    ap.add_argument("--upright", default="")
    ap.add_argument("--sample-out", default="")
    args = ap.parse_args()

    jsonl = args.jsonl or os.path.join(BLOCKS, "江西省材料价格参考信息%s年第%d期.ocr.jsonl"
                                       % (args.issue[:4], int(args.issue[5:7])))
    per_page = m.load_blocks(jsonl)
    rows = list(csv.DictReader(open(args.csvp, encoding="utf-8-sig")))
    if not rows:
        print("NO_ROWS"); return 3
    per_rows = Counter(int(r["页码"]) for r in rows)

    # ① 漏页：页内 13% 块 ≥5 且 产出行×2 < 块数
    leak = []
    for pno in sorted(per_page):
        pct = sum(1 for b in per_page[pno] if m.TAX_RE.match(b["text"].strip()))
        n = per_rows.get(pno, 0)
        if pct >= 5 and n * 2 < pct:
            leak.append((pno, pct, n))
    g1 = len(leak) <= 2

    # ② 缺单位/缺规格
    miss_u = sum(1 for r in rows if not r["单位"])
    miss_s = sum(1 for r in rows if not r["规格型号"])
    ru, rs = miss_u / len(rows), miss_s / len(rows)
    g2 = ru < 0.03 and rs < 0.15

    # ④ 行数 / 13% 块数
    b13 = sum(sum(1 for b in bl if m.TAX_RE.match(b["text"].strip())) for bl in per_page.values())
    ratio = len(rows) / b13 if b13 else 0
    g4 = ratio >= 0.8

    # ⑤ 城市归属一致率（Chief 2026-11-11：必须 100%，不一致即该期不写库）
    from collections import defaultdict as _dd
    blocks = m.load_blocks(jsonl)
    up_p = args.upright or os.path.join(BLOCKS, "upright_%s.jsonl" % args.issue.replace("-", ""))
    upb = m.load_blocks(up_p) if os.path.exists(up_p) else {}
    by_page = _dd(list)
    for r in rows:
        if "分市" in (r.get("备注") or ""):
            by_page[int(r["页码"])].append(r)
    CITY_SET = set(m.CITY_DEFAULT)
    mism, checked = [], 0
    for pno, prs in sorted(by_page.items()):
        bl = upb.get(pno) or blocks.get(pno) or []
        title_city = m.page_title_city(bl)
        got = {r["城市"] for r in prs if r["城市"] not in ("分市·待核实",)}
        county = {c for c in got if (c.endswith("县") or c.endswith("区"))}
        if county and title_city:
            bad = {c for c in got if c in CITY_SET and (c + "市") != title_city}
            checked += 1
            if bad:
                mism.append((pno, title_city, sorted(bad)))
    g5 = not mism
    # ③ 抽 20 行（按页分层）供回原件核对
    rnd = random.Random(20261111)
    by_page = {}
    for r in rows:
        by_page.setdefault(int(r["页码"]), []).append(r)
    pages = sorted(by_page)
    pick_pages = rnd.sample(pages, min(20, len(pages)))
    sample = [rnd.choice(by_page[p]) for p in pick_pages]
    sample_out = args.sample_out or os.path.join(WS, "out", "信息价", "_gate", args.issue)
    os.makedirs(sample_out, exist_ok=True)
    sp = os.path.join(sample_out, "sample20.csv")
    with open(sp, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(sample[0].keys()))
        w.writeheader()
        w.writerows(sample)

    print("== %s 入库闸门 ==" % args.issue)
    print("行数 %d；页 %d；13%% 块 %d；行/块 %.2f" % (len(rows), len(per_rows), b13, ratio))
    print("① 漏页 %d 页（门槛 ≤2）→ %s" % (len(leak), "PASS" if g1 else "FAIL"))
    if leak:
        print("   漏页明细(页,13%块,行):", leak)
    print("② 缺单位 %.2f%%（<3%%）、缺规格 %.2f%%（<15%%）→ %s"
          % (ru * 100, rs * 100, "PASS" if g2 else "FAIL"))
    print("④ 行数/13%%块 %.2f（≥0.8）→ %s" % (ratio, "PASS" if g4 else "FAIL"))
    print("⑤ 城市归属一致率：抽查县区表页 %d 个、不一致 %d → %s"
          % (checked, len(mism), "PASS" if g5 else "FAIL"))
    if mism:
        for pno, tc, bad in mism[:10]:
            print("   ✗ p%d 页标题属%s，却出现 %s" % (pno, tc, "、".join(bad)))
    print("③ 回原件抽样 20 行 → %s（待视觉/逐字核对后回填）" % sp)
    res = dict(issue=args.issue, rows=len(rows), pages=len(per_rows), b13=b13, ratio=round(ratio, 3),
               leak=leak, miss_unit=round(ru, 4), miss_spec=round(rs, 4),
               g1=g1, g2=g2, g4=g4, g5=g5, city_pages_checked=checked, city_mismatch=mism,
               sample=sp, sample_n=len(sample))
    with open(os.path.join(sample_out, "gate.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    ok = g1 and g2 and g4 and g5
    print("GATES_1_2_4_5=%s（③ 未回填）" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
