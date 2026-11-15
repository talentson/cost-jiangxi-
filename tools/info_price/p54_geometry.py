# -*- coding: utf-8 -*-
"""p54 几何抽取：先用矢量线判断可用性，否则用像素投影找横线。
输出 _gate\p54_几何.json
"""
import json, os, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
import fitz

PDF = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息\2021-06-30_江西省材料价格参考信息2021年第6期\江西省材料价格参考信息2021年第6期.pdf"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
doc = fitz.open(PDF)
pg = doc[53]
dr = pg.get_drawings()
print("p54 矢量图形对象 %d 个" % len(dr))
hlines = []
for d in dr:
    for it in d["items"]:
        if it[0] == "l":
            p1, p2 = it[1], it[2]
            if abs(p1.y - p2.y) < 0.6 and abs(p1.x - p2.x) > 20:
                hlines.append((round(p1.y, 1), round(min(p1.x, p2.x), 1), round(max(p1.x, p2.x), 1)))
        elif it[0] == "re":
            r = it[1]
            hlines.append((round(r.y0, 1), round(r.x0, 1), round(r.x1, 1)))
            hlines.append((round(r.y1, 1), round(r.x0, 1), round(r.x1, 1)))
ys = sorted({h[0] for h in hlines})
print("横线 y 值 %d 个：%s%s" % (len(ys), ys[:12], " …" if len(ys) > 12 else ""))
gaps = [round(b - a, 1) for a, b in zip(ys, ys[1:])]
print("相邻间距分布：", Counter(gaps).most_common(8))
print("最大间距 %s / 最小 %s" % (max(gaps) if gaps else "-", min(gaps) if gaps else "-"))

info = dict(page=54, rect=[round(pg.rect.width, 1), round(pg.rect.height, 1)],
            vector_objects=len(dr), hline_count=len(hlines),
            ys=ys, gaps=gaps,
            gap_hist=dict(Counter(gaps).most_common(20)),
            lines=[dict(y=h[0], x0=h[1], x1=h[2], width=round(h[2] - h[1], 1)) for h in hlines])
open(os.path.join(GATE, "p54_几何.json"), "w", encoding="utf-8").write(
    json.dumps(info, ensure_ascii=False, indent=1))
print("-> _gate/p54_几何.json")
doc.close()
