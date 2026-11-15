# -*- coding: utf-8 -*-
"""2021-06 指定行列位抽检：按 page:seq 逐行核「库内 city 价」= 「原图该城市列的值」。
用转正 OCR 块 + 中点分格取词；一列多值报 LOCATE_AMBIGUOUS。
用法：python verify_2021_rows.py
"""
import csv, importlib.util, os, sys
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
P = os.path.join(WS, "tools", "info_price", "parse_info_price_ocr.py")
s = importlib.util.spec_from_file_location("m", P); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
CSV21 = os.path.join(WS, "out", "信息价", "csv_2021", "2021-06.v10.csv")
UP = os.path.join(WS, "out", "信息价", "ocr2021_blocks", "upright_202106.jsonl")
GATE = os.path.join(WS, "out", "信息价", "_gate")
TARGETS = [("p66", 66, "24"), ("p62", 62, "23"), ("p62", 62, "24"), ("p62", 62, "18"),
           ("p59", 59, "8"), ("p64", 64, "20"), ("p64", 64, "2"),
           ("p65", 65, "20"), ("p65", 65, "21")]

rows = list(csv.DictReader(open(CSV21, encoding="utf-8-sig")))
up = m.load_blocks(UP)
out = []
for tag, pno, seq in TARGETS:
    cand = [r for r in rows if int(r["页码"]) == pno and (r["序号"] or "").strip() == seq]
    if not cand:
        print("  [缺行] %s seq%s 库内无该序号行" % (tag, seq)); continue
    bl = up.get(pno) or []
    cols, hy = m.build_columns(bl)
    city_cols = {k: v for k, v in cols.items() if m.is_city_token(k)}
    # 行带：序号块
    hit = next((b for b in bl if b["text"].strip() == seq and (not hy or b["y0"] > hy)), None)
    if hit is None:
        print("  [定位失败] %s seq%s" % (tag, seq)); continue
    yc = (hit["y0"] + hit["y1"]) / 2
    band = [b for b in bl if abs((b["y0"] + b["y1"]) / 2 - yc) < 12]
    name = cand[0]["材料名称"]
    print("\n%s seq%s %s（库内 %d 城市行）" % (tag, seq, name[:16], len(cand)))
    for r in cand:
        k = r["城市"]
        if k not in city_cols:
            continue
        c0, c1, cc = city_cols[k]
        vals = [b["text"].strip() for b in sorted(band, key=lambda b: b["x0"])
                if c0 - 4 <= (b["x0"] + b["x1"]) / 2 <= c1 + 4 and b["text"].strip()]
        nums = [v for v in vals if v.replace(".", "").replace(",", "").isdigit()]
        if len(nums) > 1:
            verdict, cell = "LOCATE_AMBIGUOUS", "/".join(nums[:3])
        else:
            cell = nums[0] if nums else ""
            try:
                verdict = "一致" if abs(float(cell) - float(r["价格"])) < 0.011 else "不一致"
            except ValueError:
                verdict = "不一致"
        out.append(dict(页=tag, 序号=seq, 材料名称=name, 规格=r["规格型号"], 城市=k,
                        库内价=r["价格"], 原图价=cell, 判定=verdict))
        print("    %-4s 库内 %-9s 原图 %-9s %s" % (k, r["价格"], cell, verdict))
p = os.path.join(GATE, "列位校验_2021-06_指定行.csv")
with open(p, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
okn = sum(1 for x in out if x["判定"] == "一致")
amb = sum(1 for x in out if x["判定"] == "LOCATE_AMBIGUOUS")
print("\n合计 %d 个城市格：一致 %d、不一致 %d、定位歧义 %d"
      % (len(out), okn, len(out) - okn - amb, amb))
print("->", p)
