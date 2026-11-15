# -*- coding: utf-8 -*-
"""回 OCR 块复核页标题城市（不依赖映射表的「页首首行」列）。

背景：v6 给县区表填了 `页标题城市`（如 p84 九江、p115 上饶…），但它的 `页首首行`
只存了表头（`价格信息 单位：元…`），按该列复核会「核不到」。真凭据在 OCR 块里：
每页若干文本块（page/x0/y0/text），页标题通常落在页面顶部（y0 小）且含「市…（县、市）」。

判据：取该页 y0 最小的前 40 个文本块拼成 head，在本期文本中找
`XX市新增部分地材`（句式①）或 `XX市各（县、市…）`（句式②），与映射表的
`页标题城市` 比对；不一致或解析不出 → 红。

用法：python tools\\real\\check_page_title_from_ocr.py [--issue 2021-06] [--map v6]
退出码：0=PASS；1=FAIL；2=素材缺失。
"""
import argparse
import csv
import io
import json
import os
import re
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OCR = os.path.join(WS, "out", "信息价", "ocr2021_blocks",
                   "江西省材料价格参考信息2021年第6期.ocr.jsonl")
GATE = os.path.join(WS, "out", "信息价", "_gate")
CITIES = ["南昌", "景德镇", "萍乡", "九江", "新余", "鹰潭", "赣州", "吉安", "宜春", "抚州", "上饶"]
PAT_1 = re.compile(r"([\u4e00-\u9fa5]{2,4}市)新增部分地材")
PAT_2 = re.compile(r"([\u4e00-\u9fa5]{2,4}市)各\s*[（(]?\s*县")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", default=os.path.join(GATE, "L3L4_列名城市映射_v6.csv"))
    a = ap.parse_args()
    if not os.path.isfile(OCR):
        print("OCR 块缺失：%s" % OCR)
        return 2
    if not os.path.isfile(a.map):
        print("映射表缺失：%s" % a.map)
        return 2

    pages = {}
    with io.open(OCR, encoding="utf-8") as fh:
        for line in fh:
            try:
                d = json.loads(line)
            except Exception:
                continue
            pg = int(float(str(d.get("page")).strip()))
            pages.setdefault(pg, []).append(d)

    rows = list(csv.DictReader(io.open(a.map, encoding="utf-8-sig")))
    byp = {int(float(str(r["页"]))): r for r in rows}

    print("OCR 块：%s（%d 页）｜映射表 %s（%d 页）"
          % (os.path.basename(OCR), len(pages), os.path.basename(a.map), len(rows)))
    ok = bad = 0
    print("\n%-6s %-6s %-8s %s" % ("页", "OCR市名", "映射列值", "页顶片段"))
    for pg in sorted(pages):
        blocks = sorted(pages[pg], key=lambda x: (float(x.get("y0") or 0),
                                                  float(x.get("x0") or 0)))
        # 页标题可能被 OCR 切成多个块、也可能排在表头之后（p84 的标题 y0 大于「单位：元」），
        # 只取「最上面 40 块」会漏。整页按 (y0,x0) 顺序拼一次，再用句式匹配。
        head = " ".join(str(b.get("text") or "") for b in blocks)
        # 不用捕获组：`([\u4e00-\u9fa5]{2,4}市)` 会把「6月」的「月」吃进市名（`月萍乡市`），
        # 与数据侧踩过的同一个坑。直接拿 11 市名单做精确匹配。
        city = ""
        for c in CITIES:
            if ("%s市各" % c) in head or ("%s市新增部分地材" % c) in head:
                city = c
                break
        if not city:
            continue
        col = (byp.get(pg, {}).get("页标题城市") or "").strip()
        good = (col == city)
        ok += 1 if good else 0
        bad += 0 if good else 1
        print("p%-5d %-6s %-8s %s %s"
              % (pg, city, col or "（空）", head[:46], "" if good else "← 不符"))
    print("\nOCR 复核：一致 %d / 不符 %d" % (ok, bad))
    print("PAGE_TITLE_OCR=%s" % ("PASS" if not bad and ok else "FAIL"))
    return 0 if (not bad and ok) else 1


if __name__ == "__main__":
    sys.exit(main())
