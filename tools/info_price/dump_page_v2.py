# -*- coding: utf-8 -*-
"""打印指定期/页的块（原始坐标 + 转置后坐标），用于诊断竖向分市价表。
用法：python dump_page_v2.py <第几期> <页码> [显示块数]
"""
import importlib.util
import sys

sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\tools\info_price\parse_info_price_ocr.py"
spec = importlib.util.spec_from_file_location("pip_ocr", P)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

FILES = {
    1: r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第1期.ocr.jsonl",
    6: r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第6期.ocr.jsonl",
}
issue = int(sys.argv[1])
pno = int(sys.argv[2])
n = int(sys.argv[3]) if len(sys.argv) > 3 else 80
per_page = mod.load_blocks(FILES[issue])
blocks = per_page[pno]
ys = [b["y1"] for b in blocks]
xs = [b["x1"] for b in blocks]
print("p%d blocks=%d  Ymax=%.0f Xmax=%.0f" % (pno, len(blocks), max(ys), max(xs)))
tall = sum(1 for b in blocks if (b["y1"] - b["y0"]) > 1.6 * max(1.0, b["x1"] - b["x0"]))
print("高块占比 %.2f" % (tall / max(1, len(blocks))))
print("\n---- 原始坐标（按 y 排序）----")
for b in sorted(blocks, key=lambda b: (b["y0"], b["x0"]))[:n]:
    print("y=%6.0f-%6.0f x=%6.0f-%6.0f %s" % (b["y0"], b["y1"], b["x0"], b["x1"], b["text"][:44]))
rot, isrot = mod.rotate_blocks(blocks)
print("\n---- 转置后 ----", "rotated=%s" % isrot)
for b in sorted(rot, key=lambda b: (b["y0"], b["x0"]))[:n]:
    print("y=%6.0f-%6.0f x=%6.0f-%6.0f %s" % (b["y0"], b["y1"], b["x0"], b["x1"], b["text"][:44]))
