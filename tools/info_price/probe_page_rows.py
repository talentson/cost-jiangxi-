# -*- coding: utf-8 -*-
"""调试某页为何 0 行：按 y 聚类后逐行调 row_of，打印前几行的块与判定。"""
import importlib.util, sys
sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\tools\info_price\parse_info_price_ocr.py"
s = importlib.util.spec_from_file_location("m", P); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
issue, pno = sys.argv[1], int(sys.argv[2])
base = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\江西省材料价格参考信息%s年第%d期.ocr.jsonl" % (issue[:4], int(issue[5:7]))
per = m.load_blocks(base)
up = m.load_blocks(r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\upright_%s.jsonl" % issue.replace("-", ""))
src = "upright" if pno in up else "raw"
bl = up.get(pno) or per[pno]
rot, isrot = m.rotate_blocks(bl)
print("p%d 来源=%s blocks=%d rotate=%s" % (pno, src, len(bl), isrot))
hy = m.header_bottom(rot)
print("header_bottom=%s" % hy)
body = [b for b in rot if hy is None or m.yc(b) > hy + 2]
clusters = m.cluster_rows(body)
print("行簇 %d" % len(clusters))
ok = 0
for c in clusters[:6]:
    txt = [b["text"].strip() for b in c]
    r = m.row_of(c)
    print("  簇 %d 块=%d %s -> %s" % (len(c), len(c), txt[:8], "OK" if r else "None"))
    if r:
        print("      ", r)
    ok += 1 if r else 0
print("前 6 簇解析成功 %d" % ok)
