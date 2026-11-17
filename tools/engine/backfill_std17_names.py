# -*- coding: utf-8 -*-
"""用 2017 定额全文 OCR 回填 std17_item_v2 的空名称 / 劣名。

原文：sjms-re/out/ocr2017_test/2017江西省房屋建筑与装饰工程消耗量定额及统一基价表.ocr.txt
规则（保守）：只在「行首是定额编号」时取该行剩余文字为名称；单编号行才回填，多编号行跳过。
"""
from __future__ import annotations

import io
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
TXT = (r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out"
       r"\ocr2017_test\2017江西省房屋建筑与装饰工程消耗量定额及统一基价表.ocr.txt")
DB = r"D:\dsh\计价软件\out\sjms_quota.sqlite"

CODE_ONLY = re.compile(r"^\s*(\d{1,2}\s*-\s*\d{1,3})\s*$")
ANY_CODE = re.compile(r"^\s*\d{1,2}\s*-\s*\d{1,3}")


def main() -> int:
    names: dict[str, str] = {}
    with io.open(TXT, encoding="utf-8", errors="replace") as f:
        lines = [ln.rstrip("\n") for ln in f]
    # OCR 原文是「编号独占一行、名称在后续行」，取编号后第一个像名称的行
    for i, line in enumerate(lines):
        m = CODE_ONLY.match(line)
        if not m:
            continue
        code = m.group(1).replace(" ", "")
        for j in range(i + 1, min(i + 4, len(lines))):
            cand = lines[j].strip()
            if not cand or ANY_CODE.match(cand) or cand.isdigit() or len(cand) < 2:
                continue
            names.setdefault(code, cand[:60])
            break
    print("OCR 中可取名称的定额编号:", len(names))
    con = sqlite3.connect(DB)
    cur = con.cursor()
    rows = cur.execute(
        "SELECT rowid, 定额编号, 名称 FROM std17_item_v2 WHERE trust='A'").fetchall()
    filled = fixed = 0
    for rowid, code, name in rows:
        cand = names.get(code)
        if not cand:
            continue
        if not (name or "").strip():
            cur.execute("UPDATE std17_item_v2 SET 名称=? WHERE rowid=?", (cand, rowid))
            filled += 1
        elif len(name) > len(cand) + 6 and cand in name:
            continue
        elif name != cand and len(cand) > len(name):
            cur.execute("UPDATE std17_item_v2 SET 名称=? WHERE rowid=?", (cand, rowid))
            fixed += 1
    con.commit()
    empty_left = cur.execute(
        "SELECT COUNT(*) FROM std17_item_v2 WHERE trust='A' AND trim(ifnull(名称,''))=''").fetchone()[0]
    con.close()
    print(f"回填空名称 {filled} 条，替换更长名称 {fixed} 条，仍空 {empty_left} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
