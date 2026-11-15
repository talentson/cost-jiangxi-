# -*- coding: utf-8 -*-
"""相邻列检验：对抽检里「不一致」的行，打印整行各城市列的值，并判断库内价是否落在**别的城市列**。
分类（Chief 2026-11-11，只留三种）：
  相邻列命中（串列） / 同名不同规格（规格定位） / 无法解释
用法：python adjacent_column_check.py 2023-06-01 2025-06-04 …
"""
import csv, glob, os, sys
sys.stdout.reconfigure(encoding="utf-8")
import pymupdf
WS = r"D:\dsh\计价软件"
BASE = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
GATE = os.path.join(WS, "out", "信息价", "_gate")
CITY = ["南昌", "九江", "上饶", "抚州", "宜春", "吉安", "赣州", "景德镇", "萍乡", "新余", "鹰潭"]


def _isnum(s):
    try:
        float(str(s).replace(",", ""))
        return True
    except ValueError:
        return False


def find_pdf(prefix):
    d = next(os.path.join(BASE, n) for n in os.listdir(BASE) if n.startswith(prefix))
    return os.path.join(d, next(f for f in os.listdir(d) if f.lower().endswith(".pdf")))


def row_values(page, name, spec):
    words = page.get_text("words")
    hdr = {w[4]: (w[0] + w[2]) / 2 for w in words if w[4] in CITY}
    xs = sorted(hdr.items(), key=lambda kv: kv[1])
    names = [k for k, _ in xs]; poss = [v for _, v in xs]
    nm = (name or "")[:4]
    for c in [w for w in words if nm and nm in w[4] and w[1] > 90]:
        yc = (c[1] + c[3]) / 2
        band = [w for w in words if abs((w[1] + w[3]) / 2 - yc) < 8]
        txt = "".join(w[4] for w in band).replace(" ", "")
        if spec and spec.replace(" ", "")[:6] not in txt:
            continue
        vals = {}
        for i, k in enumerate(names):
            L = (poss[i - 1] + poss[i]) / 2 if i > 0 else poss[i] - 35
            R = (poss[i] + poss[i + 1]) / 2 if i < len(poss) - 1 else poss[i] + 60
            v = "".join(w[4] for w in sorted(band, key=lambda w: w[0]) if L <= (w[0] + w[2]) / 2 <= R)
            vals[k] = v.strip()
        return vals
    return None


tot = {"相邻列命中(串列)": 0, "同名不同规格": 0, "无法解释": 0, "一致": 0}
for pre in sys.argv[1:]:
    p = next(iter(glob.glob(os.path.join(GATE, "列位校验_%s.csv" % pre))), None)
    if not p:
        continue
    doc = pymupdf.open(find_pdf(pre))
    for r in csv.DictReader(open(p, encoding="utf-8-sig")):
        if r["是否一致"] == "一致":
            tot["一致"] += 1
            continue
        page = doc[int(r["页码"]) - 1]
        vals = row_values(page, r["材料名称"], r["规格"])
        if not vals:
            tot["无法解释"] += 1
            print("  [无法解释·定位不到行] %s p%s %s" % (pre[:10], r["页码"], r["材料名称"][:14]))
            continue
        stored = r["库内价"].strip()
        def _num(x):
            try:
                return float(str(x).replace(",", ""))
            except ValueError:
                return None
        hits = [k for k, v in vals.items()
                if _num(v) is not None and abs(_num(v) - _num(stored)) < 0.011]
        if hits and r["城市"] not in hits:
            tot["相邻列命中(串列)"] += 1
            print("  [串列] %s p%s %-12s city=%-4s 库内=%-8s 出现在 %s 列"
                  % (pre[:10], r["页码"], r["材料名称"][:12], r["城市"], stored, "、".join(hits)))
            print("        整行：%s" % " | ".join("%s=%s" % (k, v) for k, v in vals.items() if v))
        elif hits:
            tot["同名不同规格"] += 1
            print("  [同名不同规格] %s p%s %-12s city=%-4s 库内=%s 同列亦命中"
                  % (pre[:10], r["页码"], r["材料名称"][:12], r["城市"], stored))
        else:
            tot["无法解释"] += 1
            print("  [无法解释] %s p%s %-12s city=%-4s 库内=%-8s 整行=%s"
                  % (pre[:10], r["页码"], r["材料名称"][:12], r["城市"], stored,
                     " | ".join("%s=%s" % (k, v) for k, v in vals.items() if v)))
    doc.close()
print("\n汇总：%s" % tot)

