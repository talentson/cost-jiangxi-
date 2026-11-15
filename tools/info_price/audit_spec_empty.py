# -*- coding: utf-8 -*-
"""缺规格抽检：抽 20 行/期，回原图核「规格列是否确实空白」。
方法：定位该行（用名称块），按表头规格列 x 区间裁该行规格格，400dpi 渲染后 OCR；
      裁图存 `_gate/<期>/spec_crops/p<页>_<序号>.png` 供目视复核。
判定：OCR 出字 → `OCR漏`；OCR 无字 → `源表空`（无法定位行 → `无法判读`）。
输出：_gate/<期>/规格空判定.csv + 通过率（源表空占比）。
用法：python audit_spec_empty.py 2021-04 [--n 20]
"""
import argparse, csv, importlib.util, os, sys
sys.path.insert(0, r"D:\dsh\_py_ocr")
sys.stdout.reconfigure(encoding="utf-8")
from PIL import Image
import pymupdf as fitz
from rapidocr_onnxruntime import RapidOCR

WS = r"D:\dsh\计价软件"
P = os.path.join(WS, "tools", "info_price", "parse_info_price_ocr.py")
s = importlib.util.spec_from_file_location("m", P); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
BL = os.path.join(WS, "out", "信息价", "ocr2021_blocks")
CSV = os.path.join(WS, "out", "信息价", "csv_2021")
GATE = os.path.join(WS, "out", "信息价", "_gate")
BASE = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"


def find_pdf(issue):
    month = int(issue.split("-")[1])
    d = next(os.path.join(BASE, n) for n in os.listdir(BASE)
             if n.startswith(issue[:4]) and ("第%d期" % month) in n)
    return os.path.join(d, next(f for f in os.listdir(d) if f.lower().endswith(".pdf")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("issue")
    ap.add_argument("--n", type=int, default=20)
    a = ap.parse_args()
    issue = a.issue
    rows = [r for r in csv.DictReader(open(os.path.join(CSV, issue + ".v10.csv"), encoding="utf-8-sig"))
            if not (r.get("规格型号") or "").strip()]
    if not rows:
        print("NO_MISSING_SPEC"); return 0
    step = max(1, len(rows) // a.n)
    sample = rows[::step][:a.n]
    up_path = os.path.join(BL, "upright_%s.jsonl" % issue.replace("-", ""))
    up = m.load_blocks(up_path) if os.path.exists(up_path) else {}
    base = m.load_blocks(os.path.join(BL, "江西省材料价格参考信息%s年第%d期.ocr.jsonl"
                                      % (issue[:4], int(issue[5:7]))))
    doc = fitz.open(find_pdf(issue))
    eng = RapidOCR()
    outdir = os.path.join(GATE, issue, "spec_crops")
    os.makedirs(outdir, exist_ok=True)
    res = []
    for r in sample:
        pno = int(r["页码"])
        bl = up.get(pno) or base.get(pno) or []
        name = (r["材料名称"] or "")[:5]
        hit = next((b for b in bl if name and name in b["text"]), None)
        verdict, crop_path, ocr_txt = "无法判读", "", ""
        if hit:
            # 规格列用本页表头的列区间（优先），取不到再退回名称右侧窄带
            try:
                cols, _hy = m.build_columns(bl)
            except Exception:
                cols = {}
            sp = cols.get("规格")
            if sp:
                x0, x1 = int(sp[0]) - 6, int(sp[1]) + 6
            else:
                x0 = int(hit["x1"]) + 30
                x1 = x0 + 180
            y0 = max(0, int(hit["y0"]) - 12)
            y1 = int(hit["y1"]) + 12
            page = doc[pno - 1]
            pix = page.get_pixmap(dpi=400)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            if pno in up:                    # 该页块坐标在「转正后」的图像空间
                img = img.rotate(-90, expand=True)
            k = 400 / 200.0
            box = (int(x0 * k) // 1, int(y0 * k) // 1, int(x1 * k) // 1, int(y1 * k) // 1)
            crop = img.crop(box)
            crop_path = os.path.join(outdir, "p%d_%s.png" % (pno, r.get("序号", "0")))
            crop.save(crop_path)
            rr, _ = eng(crop_path)
            ocr_txt = " ".join(x[1] for x in (rr or []))
            verdict = "OCR漏" if ocr_txt.strip() else "源表空"
        res.append(dict(期号=issue, 页码=pno, 序号=r.get("序号", ""), 材料名称=r["材料名称"],
                        城市=r.get("城市", ""), 价格=r.get("价格", ""), 分节=r.get("分节", ""),
                        原图规格列内容=ocr_txt[:40], 判定=verdict, 裁图=os.path.basename(crop_path)))
        print("  p%-4s 序%-4s %-14s -> %-6s %s" % (pno, r.get("序号", ""), r["材料名称"][:14], verdict, ocr_txt[:30]))
    p = os.path.join(GATE, issue, "规格空判定.csv")
    with open(p, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(res[0].keys()))
        w.writeheader()
        w.writerows(res)
    empty = sum(1 for x in res if x["判定"] == "源表空")
    print("\n%s 抽检 %d 条：源表空 %d（%.0f%%）、OCR漏 %d、无法判读 %d"
          % (issue, len(res), empty, 100.0 * empty / len(res),
             sum(1 for x in res if x["判定"] == "OCR漏"), sum(1 for x in res if x["判定"] == "无法判读")))
    print("->", p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
