# -*- coding: utf-8 -*-
"""解析《江西省材料价格参考信息》PDF（文本层版本）为长表 CSV。

用法：
  python parse_info_price.py --issue-dir <期目录> --out <csv>
  python parse_info_price.py --base <各期目录> --out-dir <dir> [--years 2024,2025,2026]

输出长表字段：期号/年/月/页码/序号/材料名称/规格型号/单位/城市/价格/税率/来源PDF
其中城市列来自表头（南昌/九江/上饶/抚州/宜春/吉安/赣州/景德镇/萍乡/新余/鹰潭）。
仅适用于有文本层的期次（实测 2024—2026）；2016—2022 文本层为自定义编码，需 OCR 后另解。
"""
import argparse
import csv
import glob
import os
import re

import pymupdf

CITY_DEFAULT = ["南昌", "九江", "上饶", "抚州", "宜春", "吉安", "赣州", "景德镇", "萍乡", "新余", "鹰潭"]
TITLE_RE = re.compile(r"([\u4e00-\u9fa5]{2,4})市价格信息")
# 「详见2026年4月九江市补充部分地材」→ 结构化引用（不是垃圾，是该市该材料本期无独立价）
REF_RE = re.compile(r"详见\s*(\d{4})\s*年\s*(\d{1,2})\s*月\s*([\u4e00-\u9fa5]{2,5}?市)?\s*(.+?)信息参考价")
NUM_CELL_RE = re.compile(r"^\d+(?:\.\d+)?$")


def page_words(page):
    return page.get_text("words")  # x0,y0,x1,y1,word,block,line,word_no


def portrait_city(words, page):
    """竖版单市表：城市**只取自本页标题**（如「南昌市价格信息」），不继承、不按列序猜。"""
    if page.rect.height <= page.rect.width:
        return ""
    for w in sorted(words, key=lambda w: w[1])[:80]:
        m = TITLE_RE.search(w[4] or "")
        if m:
            c = m.group(1)
            if c in CITY_DEFAULT:
                return c
            return c if len(c) <= 3 else ""
    return ""


def parse_portrait_page(page, words, pno, issue_name, year, month, src, out_rows):
    """竖版单市表：序号｜材料名称｜规格型号｜单位｜信息参考价(元)｜增值税税率。
    判据与横版同一套（表头带 + 序号锚行 + 列边界中点），只把城市固定为页标题城市。"""
    city = portrait_city(words, page)
    if not city:
        return 0
    anchor = [w for w in words if any(k in (w[4] or "") for k in ("材料名称", "材料价格", "产品名称"))]
    if not anchor:
        return 0
    # 表头带：与「材料名称」同 y 带，且含「单位」或「规格」
    a = anchor[0]
    yc = (a[1] + a[3]) / 2
    band = [w for w in words if abs((w[1] + w[3]) / 2 - yc) <= 12]
    txt = "".join(w[4] for w in band)
    if "单位" not in txt and "规格" not in txt:
        return 0
    band.sort(key=lambda w: w[0])
    cols, cur = [], None
    for w in band:
        if cur and (w[0] - cur[3]) < 6:
            cur[0] += w[4]
            cur[3] = max(cur[3], w[2])
        else:
            cur = [w[4], w[0], w[1], w[2]]
            cols.append(cur)
    xs = [(c[1] + c[3]) / 2 for c in cols]
    labels = [c[0].strip() for c in cols]
    bounds = []
    for i in range(len(cols)):
        left = (xs[i - 1] + xs[i]) / 2 if i > 0 else xs[0] - 60
        right = (xs[i] + xs[i + 1]) / 2 if i < len(cols) - 1 else xs[-1] + 150
        bounds.append((left, right))
    hy1 = max(w[3] for w in band)
    seq_idx = next((i for i, lb in enumerate(labels) if lb in ("序号", "序 号")), 0)
    anchors = []
    for w in words:
        if w[1] < hy1:
            continue
        L, R = bounds[seq_idx]
        cx = (w[0] + w[2]) / 2
        if L <= cx <= R and re.fullmatch(r"\d{1,4}", w[4]):
            anchors.append((w[1] + w[3]) / 2)
    anchors = sorted(set(round(x, 1) for x in anchors))
    if not anchors:
        return 0
    bands = []
    for i, an in enumerate(anchors):
        top = (anchors[i - 1] + an) / 2 if i > 0 else an - 12
        bot = (an + anchors[i + 1]) / 2 if i < len(anchors) - 1 else an + 16
        bands.append((top, bot))
    cells = [dict() for _ in bands]
    for w in words:
        if w[1] < hy1 - 2:
            continue
        yc2 = (w[1] + w[3]) / 2
        for bi, (top, bot) in enumerate(bands):
            if top <= yc2 < bot:
                ci = next((i for i, (L, R) in enumerate(bounds) if L <= (w[0] + w[2]) / 2 <= R), None)
                if ci is not None:
                    cells[bi].setdefault(ci, []).append((w[0], w[4]))
                break
    n = 0
    for bi, cc in enumerate(cells):
        def ct(i):
            arr = cc.get(i)
            return "".join(t for _x, t in sorted(arr)).strip() if arr else ""
        name = spec = unit = price = tax = ""
        for ci, lb in enumerate(labels):
            s = ct(ci)
            if ("材料名称" in lb) or ("材料价格" in lb) or ("产品名称" in lb):
                name = s
            elif "规格" in lb or "型号" in lb:
                spec = (spec + s).strip()
            elif "单位" in lb:
                unit = s
            elif "税率" in lb:
                tax = s
            elif "参考价" in lb or "价格" in lb:
                price = s
        if not name:
            continue
        pv = (price or "").replace(",", "").replace(" ", "").strip()
        if not re.fullmatch(r"\d+(?:\.\d+)?", pv):
            continue            # 同横版：只认整格纯数字，交叉引用注记不算价
        out_rows.append({"期号": issue_name, "年": year, "月": month, "页码": pno + 1,
                         "序号": ct(seq_idx), "材料名称": name, "规格型号": spec, "单位": unit,
                         "城市": city, "价格": pv, "税率": tax,
                         "来源PDF": src, "布局": "竖版单市"})
        n += 1
    return n


def find_header(words):
    """返回 (header_y0, header_y1, [(label, xcenter)]) 或 None。

    表头是同一水平带上的一串词（材料名称/规格型号/单位/城市/税率），
    它们可能分属不同 (block,line)，因此按 y 中心聚类而不是按行号。
    """
    anchor = [w for w in words if "材料名称" in w[4]]
    for a in anchor:
        yc = (a[1] + a[3]) / 2
        band = [w for w in words if abs((w[1] + w[3]) / 2 - yc) <= 10]
        text = "".join(w[4] for w in band)
        if "规格" not in text:
            continue
        if sum(1 for c in CITY_DEFAULT if c in text) < 3:
            continue
        band.sort(key=lambda w: w[0])
        cols, cur = [], None
        for w in band:
            lb = w[4]
            if cur and (w[0] - cur[3]) < 6:
                cur[0] += lb
                cur[3] = max(cur[3], w[2])
            else:
                cur = [lb, w[0], w[1], w[2]]
                cols.append(cur)
        # 去掉纯装饰/空标签
        out = []
        for lb, x0, _y, x1 in cols:
            lb = lb.strip()
            if not lb:
                continue
            if lb in ("·", "-", "|"):
                continue
            out.append((lb, (x0 + x1) / 2))
        if not out:
            continue
        y0 = min(w[1] for w in band)
        y1 = max(w[3] for w in band)
        return y0, y1, out
    return None


def parse_issue(pdf_path, issue_name, out_rows):
    doc = pymupdf.open(pdf_path)
    m = re.match(r"(\d{4})-(\d{2})", os.path.basename(issue_name))
    year, month = (m.group(1), m.group(2)) if m else ("", "")
    total = 0
    for pno in range(len(doc)):
        page = doc[pno]
        words = page_words(page)
        if not words:
            continue
        hdr = find_header(words)
        if not hdr:
            # 横版表头找不到 → 试竖版单市（城市取页标题）
            n = parse_portrait_page(page, words, pno, issue_name, year, month,
                                    os.path.basename(pdf_path), out_rows)
            total += n
            continue
        hy0, hy1, cols = hdr
        # 列边界：相邻表头中心的中点；首尾外扩
        xs = [c[1] for c in cols]
        bounds = []
        for i in range(len(cols)):
            left = (xs[i - 1] + xs[i]) / 2 if i > 0 else xs[0] - 60
            right = (xs[i] + xs[i + 1]) / 2 if i < len(cols) - 1 else xs[-1] + 120
            bounds.append((left, right))
        labels = [c[0] for c in cols]
        # 序号列
        seq_idx = None
        for i, lb in enumerate(labels):
            if lb.strip() in ("序号", "序 号"):
                seq_idx = i
                break
        if seq_idx is None:
            seq_idx = 0
        # 行锚：序号列的数字词
        anchors = []
        for w in words:
            if w[1] < hy1:
                continue
            cx = (w[0] + w[2]) / 2
            L, R = bounds[seq_idx]
            if L <= cx <= R and re.fullmatch(r"\d{1,4}", w[4]):
                anchors.append((w[1] + w[3]) / 2)
        anchors = sorted(set(round(a, 1) for a in anchors))
        if not anchors:
            continue
        bands = []
        for i, a in enumerate(anchors):
            top = (anchors[i - 1] + a) / 2 if i > 0 else a - 12
            bot = (a + anchors[i + 1]) / 2 if i < len(anchors) - 1 else a + 16
            bands.append((top, bot))
        rows = [dict() for _ in bands]
        for w in words:
            if w[1] < hy1 - 2:
                continue
            yc = (w[1] + w[3]) / 2
            xc = (w[0] + w[2]) / 2
            for bi, (top, bot) in enumerate(bands):
                if top <= yc < bot:
                    col = None
                    for ci, (L, R) in enumerate(bounds):
                        if L <= xc <= R:
                            col = ci
                            break
                    if col is None:
                        continue
                    cell = rows[bi].setdefault(col, [])
                    cell.append((w[0], w[4]))
                    break
        for bi, cells in enumerate(rows):
            def cell_text(ci):
                arr = cells.get(ci)
                if not arr:
                    return ""
                return "".join(t for _, t in sorted(arr)).strip()
            seq = cell_text(seq_idx)
            name = spec = unit = ""
            for ci, lb in enumerate(labels):
                s = cell_text(ci)
                if "材料名称" in lb:
                    name = s
                elif "规格" in lb:
                    spec = s
                elif lb.strip() == "单" or "单位" in lb:
                    unit = s
            if not name:
                continue
            for ci, lb in enumerate(labels):
                city = lb.strip()
                if city not in CITY_DEFAULT:
                    continue
                val = cell_text(ci)
                price = None
                status, ref_note, ry, rm, rc, rt = "", "", "", "", "", ""
                if val:
                    v = val.replace(",", "").replace(" ", "").strip()
                    # 只接受**整格纯数字**：像「详见2026年4月九江补充地材」「2026年」「4月」这类
                    # 交叉引用注记里的年份/月份不得当价格（否则会出现 2026 元/m³、4 元/m³）
                    if NUM_CELL_RE.fullmatch(v):
                        price = v
                    elif "详见" in val:
                        # 占位行：本期该市无独立价，价格见另一张表（结构化引用，供后续回填）
                        status, ref_note = "REF_OTHER_TABLE", val.strip()
                        mref = REF_RE.search(val.replace(" ", ""))
                        if mref:
                            ry, rm, rc, rt = mref.group(1), mref.group(2).zfill(2), mref.group(3) or "", mref.group(4)
                if price is None and not status:
                    continue
                tax = ""
                for cj, lb2 in enumerate(labels):
                    if "税率" in lb2 or "税" == lb2.strip():
                        tax = cell_text(cj)
                out_rows.append({
                    "期号": issue_name, "年": year, "月": month, "页码": pno + 1,
                    "序号": seq, "材料名称": name, "规格型号": spec, "单位": unit,
                    "城市": city, "价格": price, "税率": tax,
                    "来源PDF": os.path.basename(pdf_path), "布局": "横版全省",
                    "price_status": status, "ref_note": ref_note,
                    "ref_year": ry, "ref_month": rm, "ref_city": rc, "ref_table": rt,
                })
                total += 1
    doc.close()
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="")
    ap.add_argument("--issue-dir", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--years", default="")
    args = ap.parse_args()
    years = [y.strip() for y in args.years.split(",") if y.strip()]
    targets = []
    if args.issue_dir:
        targets = [args.issue_dir]
    else:
        for d in sorted(glob.glob(os.path.join(args.base, "20*"))):
            if years and not any(os.path.basename(d).startswith(y) for y in years):
                continue
            targets.append(d)
    all_rows = []
    for d in targets:
        pdfs = glob.glob(os.path.join(d, "*.pdf"))
        if not pdfs:
            continue
        n = parse_issue(pdfs[0], os.path.basename(d), all_rows)
        print(f"[OK] {os.path.basename(d)} rows={n}")
    fields = ["期号", "年", "月", "页码", "序号", "材料名称", "规格型号", "单位", "城市", "价格", "税率",
              "来源PDF", "布局", "price_status", "ref_note", "ref_year", "ref_month", "ref_city", "ref_table"]
    if args.out:
        out = args.out
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        with open(out, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(all_rows)
        print("[SAVED]", out, len(all_rows))
    elif args.out_dir:
        os.makedirs(args.out_dir, exist_ok=True)
        by_issue = {}
        for r in all_rows:
            by_issue.setdefault(r["期号"], []).append(r)
        for issue, rows in by_issue.items():
            p = os.path.join(args.out_dir, issue + ".csv")
            with open(p, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.DictWriter(f, fieldnames=fields)
                w.writeheader()
                w.writerows(rows)
        print("[SAVED]", args.out_dir, "issues", len(by_issue), "rows", len(all_rows))


if __name__ == "__main__":
    main()


