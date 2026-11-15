# -*- coding: utf-8 -*-
"""把费用定额结构化数据 dump 成便于阅读的文本（供写规格用）。"""
import json
import pathlib

SRC = pathlib.Path(r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out")
OUT = pathlib.Path(r"D:\dsh\计价软件\out\engine")
OUT.mkdir(parents=True, exist_ok=True)

import openpyxl

wb = openpyxl.load_workbook(str(SRC / "江西省2017费用定额（结构化）.xlsx"), data_only=True)
lines = []
for ws in wb.worksheets:
    lines.append("=" * 100)
    lines.append("SHEET %s dims=%s" % (ws.title, ws.dimensions))
    for row in ws.iter_rows(values_only=True):
        cells = ["" if c is None else str(c).replace("\n", " ").strip() for c in row]
        if any(cells):
            lines.append(" | ".join(cells))
OUT.joinpath("fee2017_xlsx_dump.txt").write_text("\n".join(lines), encoding="utf-8")
print("xlsx dump lines", len(lines))

j = json.loads((SRC / "fee2017.json").read_text(encoding="utf-8"))
OUT.joinpath("fee2017_json_dump.txt").write_text(
    json.dumps(j, ensure_ascii=False, indent=1), encoding="utf-8")
print("json keys/type", type(j), (list(j.keys())[:20] if isinstance(j, dict) else len(j)))
print("json dump bytes", OUT.joinpath("fee2017_json_dump.txt").stat().st_size)
