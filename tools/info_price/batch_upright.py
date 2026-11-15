# -*- coding: utf-8 -*-
"""批处理驱动：某期的「竖排页」自动转正重 OCR → 覆盖同页 → 解析 → 跑闸门。

流程：
  1) 读该期原始 jsonl，按「高块占比 ≥0.3」挑出竖排页；再并上「13% 块≥5 但产出行≈0」的漏页；
  2) 每页 OCR 两种角度（-90 先试；若结果仍是竖排则改 +90），用「横排块占比」评分选优；
  3) 合并写 upright_<YYYYMM>.jsonl（含 upright=1）；
  4) 调 parse_info_price_ocr.py 出 CSV，再调 verify_ocr_issue.py 跑闸门。

用法：python batch_upright.py 2021-02 [--pages 1,2,3] [--max-pages N] [--no-gate]
退出码 0=完成（闸门结果见 stdout）；3=该期缺 jsonl
"""
import argparse, importlib.util, json, os, subprocess, sys
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"D:\dsh\_py_ocr")
WS = r"D:\dsh\计价软件"
BL = os.path.join(WS, "out", "信息价", "ocr2021_blocks")
CSV = os.path.join(WS, "out", "信息价", "csv_2021")
PY = r"D:\工作\audit\.venv\Scripts\python.exe"

P = os.path.join(WS, "tools", "info_price", "parse_info_price_ocr.py")
spec = importlib.util.spec_from_file_location("pip_ocr", P)
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)


def tall_ratio(blocks):
    if not blocks:
        return 0.0
    tall = sum(1 for b in blocks if (b["y1"] - b["y0"]) > 1.6 * max(1.0, b["x1"] - b["x0"]))
    return tall / len(blocks)


def horizontal_ratio(blocks):
    if not blocks:
        return 0.0
    wide = sum(1 for b in blocks if "一" <= max(b["text"] or "一") <= "\u9fff"
               and (b["x1"] - b["x0"]) > 1.2 * max(1.0, b["y1"] - b["y0"]))
    return wide / len(blocks)


def ocr_pages(issue, pages, rotate):
    from ocr_rotated_pages import find_pdf  # 同目录脚本复用
    import pymupdf as fitz
    from PIL import Image
    from rapidocr_onnxruntime import RapidOCR
    eng = RapidOCR()
    doc = fitz.open(find_pdf(issue))
    out = {}
    tmp = os.path.join(WS, "_tmp", "rot_%s.png" % issue)
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    for pno in pages:
        doc[pno - 1].get_pixmap(dpi=200).save(tmp)
        img = Image.open(tmp).rotate(rotate, expand=True)
        img.save(tmp)
        res, _ = eng(tmp)
        bl = []
        for item in res or []:
            box, text, score = item[0], item[1], float(item[2])
            xs = [p[0] for p in box]; ys = [p[1] for p in box]
            bl.append({"page": pno, "upright": 1, "x0": round(min(xs), 2), "y0": round(min(ys), 2),
                       "x1": round(max(xs), 2), "y1": round(max(ys), 2),
                       "text": text, "score": round(score, 4)})
        out[pno] = bl
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("issue")
    ap.add_argument("--pages", default="")
    ap.add_argument("--max-pages", type=int, default=0)
    ap.add_argument("--no-gate", action="store_true")
    ap.add_argument("--force-ocr", action="store_true", help="忽略已有转正页，强制重新 OCR")
    a = ap.parse_args()
    issue = a.issue
    src = os.path.join(BL, "江西省材料价格参考信息%s年第%d期.ocr.jsonl" % (issue[:4], int(issue[5:7])))
    if not os.path.exists(src):
        print("NO_JSONL", src); return 3
    per = m.load_blocks(src)
    print("%s 页 %d 块 %d" % (issue, len(per), sum(len(v) for v in per.values())), flush=True)

    # 1) 候选页：竖排页 + 13% 块多但出行为 0 的页
    raw_csv = os.path.join(CSV, "_raw", issue + ".csv")
    per_rows = {}
    if os.path.exists(raw_csv):
        import csv as _csv
        for r in _csv.DictReader(open(raw_csv, encoding="utf-8-sig")):
            per_rows[int(r["页码"])] = per_rows.get(int(r["页码"]), 0) + 1
    cand = []
    for pno, bl in per.items():
        t13 = sum(1 for b in bl if m.TAX_RE.match(b["text"].strip()))
        if tall_ratio(bl) >= 0.30 and t13 >= 3:
            cand.append(pno)
        elif t13 >= 5 and per_rows.get(pno, 0) * 2 < t13:
            cand.append(pno)
    if a.pages:
        cand = [int(x) for x in a.pages.split(",")]
    cand = sorted(set(cand))
    if a.max_pages:
        cand = cand[:a.max_pages]
    print("候选页 %d：%s" % (len(cand), cand), flush=True)
    if not cand:
        print("NO_CANDIDATE"); return 0

    # 2) OCR：四角度试（-90/90/0/180），取「竖排占比最低、横排占比最高」者
    #    已有转正页默认**复用**（不重复 OCR）；需要重识别时加 --force-ocr
    outj = os.path.join(BL, "upright_%s.jsonl" % issue.replace("-", ""))
    existing = m.load_blocks(outj) if os.path.exists(outj) else {}
    up = {}
    for i, pno in enumerate(cand, 1):
        if not a.force_ocr and pno in existing:
            up[pno] = existing[pno]
            print("  p%-4d 复用已有转正块 blocks=%d" % (pno, len(up[pno])), flush=True)
            continue
        best = None
        for rot in (-90, 90, 0, 180):
            bls = ocr_pages(issue, [pno], rot)[pno]
            tr, hr = tall_ratio(bls), horizontal_ratio(bls)
            score = (tr, -hr)
            if best is None or score < best[0]:
                best = (score, bls, rot)
            if tr < 0.2:               # 已是横排，提前结束
                break
        up[pno] = best[1]
        print("  p%-4d blocks=%-4d rot=%+4d 横排 %.2f 竖排 %.2f"
              % (pno, len(best[1]), best[2], horizontal_ratio(best[1]), tall_ratio(best[1])), flush=True)

    outj = os.path.join(BL, "upright_%s.jsonl" % issue.replace("-", ""))
    merged = {}
    if os.path.exists(outj):                      # 合并写入：保留已转正的其他页，只覆盖本次页
        for p, bl in m.load_blocks(outj).items():
            merged[p] = bl
    merged.update(up)
    with open(outj, "w", encoding="utf-8") as fh:
        for pno in sorted(merged):
            for b in merged[pno]:
                fh.write(json.dumps(b, ensure_ascii=False) + "\n")
    print("upright jsonl -> %s（本次 %d 页，合并后 %d 页）" % (outj, len(up), len(merged)), flush=True)

    # 3) 解析
    csvp = os.path.join(CSV, issue + ".v10.csv")
    cmd = [PY, P, "--jsonl", src, "--upright-jsonl", outj, "--issue", issue, "--out", csvp]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    print(r.stdout.strip() or r.stderr.strip(), flush=True)

    # 4) 闸门
    if not a.no_gate:
        r2 = subprocess.run([PY, os.path.join(WS, "tools", "info_price", "verify_ocr_issue.py"), issue, csvp],
                            capture_output=True, text=True, encoding="utf-8")
        print(r2.stdout.strip() or r2.stderr.strip(), flush=True)
    return 0


if __name__ == "__main__":
    sys.path.insert(0, os.path.join(WS, "tools", "info_price"))
    raise SystemExit(main())

