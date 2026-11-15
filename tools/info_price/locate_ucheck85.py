# -*- coding: utf-8 -*-
"""85 条单位量级候选回图：定位原行并裁图。
策略：先试 PDF 文本层按「材料名称」定位 y 带（数字版 PDF 可直接命中）；
命中则按该行 y 带整幅横向裁图；未命中则整页渲染，交给人工看图。
产物：out\信息价\_gate\_ucheck85\p<期>_<页>_<序>.png + locate.json
"""
import os, sys, json, re
import pymupdf

sys.stdout.reconfigure(encoding="utf-8")

ROOT = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
OUT = r"D:\dsh\计价软件\out\信息价\_gate\_ucheck85"
os.makedirs(OUT, exist_ok=True)

# 序, 期次目录关键字, 页, 名称
SAMPLES = [
    (1, "2021-06-30", 24, "脚手架钢管"),
    (2, "2021-10", 110, "中钢板"),
    (3, "2023-02-02", 87, "普通标砖"),
    (4, "2023-03-06", 59, "干混砌筑砂浆"),
    (5, "2023-03-06", 59, "干混地面砂浆"),
    (6, "2023-03-06", 72, "普通标砖"),
    (7, "2023-04-03", 68, "干混地面砂浆"),
    (8, "2023-04-03", 86, "普通标砖"),
    (9, "2023-04-03", 111, "煤矸石烧结多孔砖"),
    (10, "2023-05-06", 96, "普通标砖"),
]

dirs = [d for d in os.listdir(ROOT) if os.path.isdir(os.path.join(ROOT, d))]
print("期目录数:", len(dirs))


def pick_dir(key):
    """按 '2023-02' 这类关键字挑目录；2023 的期号与日期不对应，按目录出现顺序映射已在样本表里给定。"""
    hits = [d for d in dirs if key in d]
    return sorted(hits)


locate = []
for idx, key, page_no, name in SAMPLES:
    cands = pick_dir(key)
    if not cands:
        locate.append(dict(seq=idx, key=key, page=page_no, name=name, status="NO_DIR"))
        print(f"[{idx}] {key} 目录未找到")
        continue
    d = os.path.join(ROOT, cands[0])
    pdfs = [f for f in os.listdir(d) if f.lower().endswith(".pdf")]
    if not pdfs:
        locate.append(dict(seq=idx, key=key, page=page_no, name=name, status="NO_PDF"))
        continue
    doc = pymupdf.open(os.path.join(d, pdfs[0]))
    if page_no > doc.page_count:
        locate.append(dict(seq=idx, key=key, page=page_no, name=name,
                           status="PAGE_OOR", pages=doc.page_count))
        doc.close()
        print(f"[{idx}] {cands[0]} p{page_no} 超页数 {doc.page_count}")
        continue
    page = doc[page_no - 1]
    txt = page.get_text("words")  # (x0,y0,x1,y1,word,block,line,word_no)
    hits = [w for w in txt if name[:4] in w[4]]
    if not hits:
        # 文本层没有：整页渲染供人工看
        out = os.path.join(OUT, f"s{idx:02d}_{key}_p{page_no}_full.png")
        page.get_pixmap(dpi=150).save(out)
        locate.append(dict(seq=idx, key=key, page=page_no, name=name, dir=cands[0],
                           pdf=pdfs[0], status="NO_TEXT_LAYER", out=out,
                           words=len(txt)))
        print(f"[{idx}] {key} p{page_no} 无文本层命中（words={len(txt)}）→ 整页图 {os.path.basename(out)}")
        doc.close()
        continue
    w = hits[0]
    y0, y1 = w[1], w[3]
    r = page.rect
    band = pymupdf.Rect(r.x0, max(r.y0, y0 - 4), r.x1, min(r.y1, y1 + 4))
    out = os.path.join(OUT, f"s{idx:02d}_{key}_p{page_no}_band.png")
    page.get_pixmap(dpi=220, clip=band).save(out)
    locate.append(dict(seq=idx, key=key, page=page_no, name=name, dir=cands[0],
                       pdf=pdfs[0], status="OK", y=(round(y0, 1), round(y1, 1)),
                       out=out, hits=len(hits)))
    print(f"[{idx}] {key} p{page_no} 命中 y={y0:.0f}-{y1:.0f} → {os.path.basename(out)}")
    doc.close()

json.dump(locate, open(os.path.join(OUT, "locate.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("\n写出", os.path.join(OUT, "locate.json"))
