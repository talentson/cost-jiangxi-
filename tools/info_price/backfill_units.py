# -*- coding: utf-8 -*-
"""单位高置信回填：对「原图有单位（可回填）」行，同页同格 400dpi 重识别 + 裁图留证。
只处理 UNVERIFIED分流.csv 里 A_可高置信回填 的行；识别到单位词才回填，否则保持空。
回填结果写 unit_status='VERIFIED_BACKFILL'、unit_src='400dpi重识别'、verified_by/at，裁图入 _gate/<期>/unit_crops/。
用法：python backfill_units.py 2021-06
输出：_gate/<期>/unit_backfill.csv（含裁图路径与判定）+ 控制台统计
"""
import argparse, csv, importlib.util, os, sys, time
sys.path.insert(0, r"D:\dsh\_py_ocr")
sys.stdout.reconfigure(encoding="utf-8")
from PIL import Image
import pymupdf as fitz
from rapidocr_onnxruntime import RapidOCR

WS = r"D:\dsh\计价软件"
P = os.path.join(WS, "tools", "info_price", "parse_info_price_ocr.py")
s = importlib.util.spec_from_file_location("m", P); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
BL = os.path.join(WS, "out", "信息价", "ocr2021_blocks")
GATE = os.path.join(WS, "out", "信息价", "_gate")
BASE = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
UNIT_OK = {"t", "T", "m", "m2", "m3", "kg", "吨", "米", "只", "个", "套", "根", "块", "张", "台班", "组", "桶", "卷", "千块"}


def find_pdf(issue):
    month = int(issue.split("-")[1])
    d = next(os.path.join(BASE, n) for n in os.listdir(BASE)
             if n.startswith(issue[:4]) and ("第%d期" % month) in n)
    return os.path.join(d, next(f for f in os.listdir(d) if f.lower().endswith(".pdf")))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("issue"); a = ap.parse_args()
    issue = a.issue
    split = os.path.join(GATE, issue, "UNVERIFIED分流.csv")
    if not os.path.exists(split):
        print("NO_SPLIT", split); return 3
    rows = [r for r in csv.DictReader(open(split, encoding="utf-8-sig")) if r["分流"].startswith("A_")]
    up = m.load_blocks(os.path.join(BL, "upright_%s.jsonl" % issue.replace("-", "")))
    base = m.load_blocks(os.path.join(BL, "江西省材料价格参考信息%s年第%d期.ocr.jsonl"
                                      % (issue[:4], int(issue[5:7]))))
    doc = fitz.open(find_pdf(issue)); eng = RapidOCR()
    outdir = os.path.join(GATE, issue, "unit_crops"); os.makedirs(outdir, exist_ok=True)
    res, filled = [], 0
    for i, r in enumerate(rows, 1):
        pno = int(r["页码"]); bl = up.get(pno) or base.get(pno) or []
        nm = (r["材料名称"] or "")[:5]
        hit = next((b for b in bl if nm and nm in b["text"]), None)
        crop_rel = ""; got = ""
        if hit:
            try:
                cols, _ = m.build_columns(bl)
            except Exception:
                cols = {}
            u = cols.get("单位")
            x0, x1 = (int(u[0]) - 8, int(u[1]) + 8) if u else (int(hit["x0"]) - 120, int(hit["x0"]) - 20)
            y0, y1 = max(0, int(hit["y0"]) - 12), int(hit["y1"]) + 12
            pix = doc[pno - 1].get_pixmap(dpi=400)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            if pno in up:
                img = img.rotate(-90, expand=True)
            k = 2.0
            crop = img.crop((int(x0 * k), int(y0 * k), int(x1 * k), int(y1 * k)))
            cp = os.path.join(outdir, "p%d_%s.png" % (pno, r["序号"] or i))
            crop.save(cp); crop_rel = os.path.relpath(cp, WS)
            rr, _ = eng(cp)
            txt = "".join(x[1] for x in (rr or [])).strip()
            got = txt if txt in UNIT_OK else ""
        if got:
            filled += 1
        res.append(dict(期号=issue, 页码=pno, 序号=r["序号"], 材料名称=r["材料名称"], 规格=r["规格型号"],
                        城市=r["城市"], 价格=r["价格"], 回填单位=got, 判定=("已回填" if got else "未识别到单位"),
                        裁图=crop_rel, verified_by="计价数据", verified_at=time.strftime("%Y-%m-%d %H:%M:%S"),
                        unit_src="400dpi重识别", unit_status="VERIFIED_BACKFILL" if got else "UNVERIFIED"))
        if i % 50 == 0:
            print("  ... %d/%d 已回填 %d" % (i, len(rows), filled), flush=True)
    p = os.path.join(GATE, issue, "unit_backfill.csv")
    with open(p, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(res[0].keys())); w.writeheader(); w.writerows(res)
    print("%s：可回填候选 %d 行，成功回填 %d（%.1f%%），未识别 %d"
          % (issue, len(rows), filled, 100.0 * filled / len(rows) if rows else 0, len(rows) - filled))
    print("->", p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
