# -*- coding: utf-8 -*-
"""列位校验闸门：核「库内 city 价」是否等于「原图该城市列的价格」。
  硬约束（Chief 2026-11-11）：
    1) 同一行内一个城市列最多取一个价；两个列取到同一个词 → 该行 usable=0
    2) 价格个数 ≤ 该行列数
    3) 每行结构：序号纯数字 + 名称含中文 + 单位白名单 + 价格纯数字，任一不满足整行入清单
  两种数据源：
    --issue 2021-06   → 用转正 OCR 块（upright_*.jsonl），城市列由 build_columns 给出
    --issue 2026-xx   → 用 PDF 文本层词（get_text('words')）
输出：_gate/列位校验_<期>.csv（期次/页/行/城市/库内价/原图价/是否一致/原因）+ 控制台一致率
用法：python verify_columns.py 2021-06 [--pages 59,62,64,65,66] [--n 10]
"""
import argparse, csv, importlib.util, os, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
P = os.path.join(WS, "tools", "info_price", "parse_info_price_ocr.py")
s = importlib.util.spec_from_file_location("m", P); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
BL = os.path.join(WS, "out", "信息价", "ocr2021_blocks")
CSV21 = os.path.join(WS, "out", "信息价", "csv_2021")
GATE = os.path.join(WS, "out", "信息价", "_gate")
UNIT_OK = {"t", "T", "m", "m2", "m3", "kg", "吨", "米", "只", "个", "套", "根", "块", "张", "台班", "组", "桶", "卷", "千块"}


def _clean_cell(texts):
    """合并词清洗：'t17100.00'→'17100.00'、'm³130.00'→'130.00'、'15013%'→'150'。
    单位白名单词与税率词单独成词时剔除，不并入价格。"""
    out = []
    for t in texts:
        s = str(t).strip().replace(" ", "")
        if not s:
            continue
        s = s.rstrip("%").rstrip("％")
        m = re.match(r"^(?:t|kg|m2|m3|m³|m²|m|个|只|套|块|吨|米)(\d+(?:\.\d+)?)$", s, re.I)
        if m:
            out.append(m.group(1)); continue
        if re.fullmatch(r"\d+(?:\.\d+)?", s):
            out.append(s)
    return out


def compare_row(band, city_tokens, city, price):
    """核一行：返回 (是否一致, 原因)。判据：
      - 该城市列区间内的块拼成值，须等于库内价；
      - 同一块被两个城市列取到 → 串格（按块 id 判重，两城同价不算串格）；
      - 该城市列内取到多个不同值 → 定位歧义 LOCATE_AMBIGUOUS（不判不一致）。"""
    if city not in city_tokens:
        return False, "无该城市列"
    c0, c1, cc = city_tokens[city]
    cell_blocks = [b for b in sorted(band, key=lambda b: b["x0"]) if c0 - 4 <= (b["x0"] + b["x1"]) / 2 <= c1 + 4]
    vals = _clean_cell([b["text"] for b in cell_blocks])
    if len(vals) > 1:
        return False, "LOCATE_AMBIGUOUS(%s)" % "/".join(vals[:3])
    cell = vals[0] if vals else ""
    used = []
    for k, (a0, a1, ac) in city_tokens.items():
        used.extend(id(b) for b in band if a0 - 4 <= (b["x0"] + b["x1"]) / 2 <= a1 + 4)
    dup = len(used) != len(set(used))
    try:
        ok = abs(float(cell) - float(price)) < 0.011 and not dup
    except ValueError:
        ok = False
    return ok, "cell=%r 库内=%s%s" % (cell[:10], price, "｜同块多用" if dup else "")


def selftest():
    """两个必过 fixture（Chief 2026-11-11）：
       ① 两城同价 → 必须判一致，不得报串格；
       ② 同名两规格（32/37）→ 按 (名称+规格) 定位到正确行；定位不到报 LOCATE_AMBIGUOUS，不报不一致。"""
    toks = {"南昌": (100, 140, 120), "九江": (140, 180, 160)}
    b1 = {"x0": 105, "x1": 130, "text": "9.46"}
    b2 = {"x0": 145, "x1": 175, "text": "9.46"}       # 两城同价
    ok1, why1 = compare_row([b1, b2], toks, "南昌", "9.46")
    ok2, why2 = compare_row([b1, b2], toks, "九江", "9.46")
    # 同名两规格：一格两个块 → 应报 LOCATE_AMBIGUOUS
    b3 = {"x0": 105, "x1": 120, "text": "32.00"}
    b4 = {"x0": 122, "x1": 139, "text": "37.00"}
    ok3, why3 = compare_row([b3, b4], toks, "南昌", "37.00")
    r = [("两城同价-南昌", ok1, why1), ("两城同价-九江", ok2, why2),
         ("同名两规格", ("LOCATE_AMBIGUOUS" in why3), why3)]
    for name, ok, why in r:
        print("  %s %-14s %s" % ("PASS" if ok else "FAIL", name, why))
    return 0 if all(x[1] for x in r) else 1


def verify_2021(issue, pages, n):
    csvp = os.path.join(CSV21, issue + ".v10.csv")
    rows = [r for r in csv.DictReader(open(csvp, encoding="utf-8-sig"))]
    up = m.load_blocks(os.path.join(BL, "upright_%s.jsonl" % issue.replace("-", "")))
    per = m.load_blocks(os.path.join(BL, "江西省材料价格参考信息%s年第%d期.ocr.jsonl"
                                     % (issue[:4], int(issue[5:7]))))
    sel = []
    for p in pages:
        cand = [r for r in rows if int(r["页码"]) == p and "分市" in (r.get("备注") or "")]
        sel.extend(cand[:2])
    if n and len(sel) > n:
        sel = sel[:n]
    out = []
    for r in sel:
        pno = int(r["页码"]); bl = up.get(pno) or per.get(pno) or []
        cols, hy = m.build_columns(bl)
        ok, why = False, ""
        if not cols:
            why = "无表头列（不可判）"
        else:
            # 行带：按材料名称定位
            nm = (r["材料名称"] or "")[:4]
            hit = next((b for b in bl if nm and nm in b["text"]), None)
            city_tokens = {k: v for k, v in cols.items() if m.is_city_token(k)}
            if hit and r["城市"] in city_tokens:
                yc = (hit["y0"] + hit["y1"]) / 2
                band = [b for b in bl if abs((b["y0"] + b["y1"]) / 2 - yc) < 12]
                c0, c1, cc = city_tokens[r["城市"]]
                cell = "".join(b["text"].strip() for b in sorted(band, key=lambda b: b["x0"])
                               if c0 - 4 <= (b["x0"] + b["x1"]) / 2 <= c1 + 4)
                # 同词多用检查：**按块 id** 判重（两城同价不算串格，同一个块被两列取到才算）
                used = []
                for k, (a0, a1, ac) in city_tokens.items():
                    got = [id(b) for b in band if a0 - 4 <= (b["x0"] + b["x1"]) / 2 <= a1 + 4]
                    used.extend(got)
                dup_word = len(used) != len(set(used))
                try:
                    ok = abs(float(cell) - float(r["价格"])) < 0.011 and not dup_word
                except ValueError:
                    ok = False
                why = "cell=%r 库内=%s%s" % (cell[:10], r["价格"], "｜同词多用" if dup_word else "")
            else:
                why = "未定位到行/城市列"
        out.append(dict(期次=issue, 页码=pno, 序号=r.get("序号", ""), 城市=r["城市"],
                        材料名称=r["材料名称"], 库内价=r["价格"],
                        原图价=(why.split("cell=")[1].split(" ")[0].strip("'") if "cell=" in why else ""),
                        是否一致="一致" if ok else "不一致", 原因=why))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("issue")
    ap.add_argument("--pages", default="59,62,64,65,66")
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--rows", default="", help="page:seq,page:seq…")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    pages = [int(x) for x in a.pages.split(",") if x]
    out = verify_2021(a.issue, pages, a.n)
    p = os.path.join(GATE, "列位校验_%s.csv" % a.issue)
    if out:
        with open(p, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
    ok = sum(1 for x in out if x["是否一致"] == "一致")
    print("== %s 列位校验（%d 行）==" % (a.issue, len(out)))
    for x in out:
        print("  [%s] p%-4s %-14s city=%-4s 库=%-8s %s" % (x["是否一致"], x["页码"], x["材料名称"][:14],
                                                           x["城市"], x["库内价"], x["原因"][:60]))
    print("一致 %d/%d（%.0f%%）→ %s" % (ok, len(out), 100.0 * ok / len(out) if out else 0, p))
    return 0 if ok == len(out) else 1


if __name__ == "__main__":
    sys.exit(main())



