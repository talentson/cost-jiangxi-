# -*- coding: utf-8 -*-
"""打印补 OCR 后 p51 的重解析行，核 硅衬底LED路灯 的单位是否有值。"""
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
TOOLS = r"D:\dsh\计价软件\tools\info_price"
JSONL = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair\江西省材料价格参考信息2021年第6期.ocr.jsonl"
spec = importlib.util.spec_from_file_location("pip_ocr", os.path.join(TOOLS, "parse_info_price_ocr.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

per_page = mod.load_blocks(JSONL)
for pno in (51,):
    rows, state = [], {"section": "", "table_page": None}
    mod.parse_page(per_page[pno], "2021-06", pno, "x", rows, state)
    print(f"p{pno} 解析行 {len(rows)}")
    for r in rows:
        print(f"  seq={r['序号']:<4} {r['材料名称'][:24]:<26} | {r['规格型号'][:14]:<16} | {r['单位']:<4} | {r['价格']}")
