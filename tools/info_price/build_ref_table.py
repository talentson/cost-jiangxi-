# -*- coding: utf-8 -*-
"""从原 PDF 重建「详见…」引用关系表（按行带整体拼注记，绕开列边界把注记切碎的问题）。
输出：_gate/引用关系.csv（期次｜页｜材料名称｜规格｜单位｜城市｜ref_note｜ref_year｜ref_month｜ref_city｜ref_table）
用法：python build_ref_table.py [--years 2026]
"""
import argparse, csv, os, re, sys
sys.stdout.reconfigure(encoding="utf-8")
import pymupdf
WS = r"D:\dsh\计价软件"
BASE = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
OUT = os.path.join(WS, "out", "信息价", "_gate", "引用关系.csv")
REF_RE = re.compile(r"(\d{4})年(\d{1,2})月([\u4e00-\u9fa5]{2,8})")
REF_HINT = ("补充", "地材", "详见")
CITY = ["南昌", "九江", "上饶", "抚州", "宜春", "吉安", "赣州", "景德镇", "萍乡", "新余", "鹰潭"]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--years", default="2023,2024,2025,2026")
    a = ap.parse_args()
    years = [y.strip() for y in a.years.split(",") if y.strip()]
    rows = []
    for n in sorted(os.listdir(BASE)):
        if not any(n.startswith(y) for y in years):
            continue
        d = os.path.join(BASE, n)
        pdfs = [f for f in os.listdir(d) if f.lower().endswith(".pdf")]
        if not pdfs:
            continue
        doc = pymupdf.open(os.path.join(d, pdfs[0]))
        for pno in range(doc.page_count):
            page = doc[pno]
            words = page.get_text("words")
            if not words:
                continue
            # 按 y 聚类行带
            words = sorted(words, key=lambda w: (w[1], w[0]))
            bands, cur = [], [words[0]]
            for w in words[1:]:
                if abs((w[1] + w[3]) / 2 - ((cur[-1][1] + cur[-1][3]) / 2)) <= 6:
                    cur.append(w)
                else:
                    bands.append(cur); cur = [w]
            bands.append(cur)
            for b in bands:
                txt = "".join(w[4] for w in b)
                m = REF_RE.search(txt)
                if not m or not any(k in txt for k in REF_HINT):
                    continue
                # 城市：注记会计在具体某城市列附近；取注记词左侧最近的城市表头不可靠，
                # 改用注记前一个数字/文本所在列 —— 这里保守只记「注记所属行」的整行信息
                left = [w[4] for w in b if w[0] < 380]
                name = ""
                for i, t in enumerate(left):
                    if t in CITY:
                        continue
                    if re.match(r"^[\u4e00-\u9fa5]{2,}$", t) and not any(c in t for c in "详见年月"):
                        name = t
                rows.append(dict(期次=n, 页码=pno + 1, 材料名称=name, 规格="", 单位="",
                                 ref_note=txt[:60], ref_year=m.group(1), ref_month=m.group(2).zfill(2),
                                 ref_city=next((c for c in CITY if c in (m.group(3) or "")), ""), ref_table=(m.group(3) or "")[:20]))
        doc.close()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else ["期次"])
        w.writeheader(); w.writerows(rows)
    print("引用关系 %d 条 -> %s" % (len(rows), OUT))
    from collections import Counter
    print("按年：", Counter(r["期次"][:4] for r in rows).most_common())
    print("按被引城市：", Counter(r["ref_city"] for r in rows if r["ref_city"]).most_common(8))


if __name__ == "__main__":
    main()




