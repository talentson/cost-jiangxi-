# -*- coding: utf-8 -*-
"""把 GB50500-2013 OCR 文本按条款号切分，生成可检索条文库（md + json）。"""
import json
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
SRC = r"D:\dsh\计价软件\samples\规范2013\ocr\GB50500-2013 建设工程工程量清单计价规范.ocr.txt"
OUT_MD = r"D:\dsh\计价软件\docs\reference\GB50500_条文索引.md"
OUT_JSON = r"D:\dsh\计价软件\samples\规范2013\GB50500_clauses.json"

text = open(SRC, encoding="utf-8").read()
text = re.sub(r"\n?===== page \d+ =====\n?", "\n", text)
lines = [ln.strip() for ln in text.split("\n")]

clause_re = re.compile(r"^(\d{1,2}\.\d{1,2}\.\d{1,2})\s*(.*)$")
items = []
cur_no, cur_buf = None, []
for ln in lines:
    m = clause_re.match(ln)
    if m:
        if cur_no:
            items.append((cur_no, "".join(cur_buf).strip()))
        cur_no, cur_buf = m.group(1), [m.group(2)]
    elif cur_no and ln:
        cur_buf.append(ln)
if cur_no:
    items.append((cur_no, "".join(cur_buf).strip()))

json.dump([{"no": n, "text": t} for n, t in items], open(OUT_JSON, "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
md = ["# GB50500-2013 条文索引（OCR 自动生成）", "",
      f"- 来源：`{SRC}`", f"- 条款 {len(items)} 条", "",
      "| 条款号 | 条文（首 90 字） |", "|---|---|"]
for n, t in items:
    md.append("| %s | %s |" % (n, t[:90].replace("|", "/")))
open(OUT_MD, "w", encoding="utf-8").write("\n".join(md))
print("条款", len(items), "→", OUT_MD)
