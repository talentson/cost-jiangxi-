# -*- coding: utf-8 -*-
"""通用：从某本计量规范 OCR 文本抽指定专业前缀的 9 位编码，补进 std13_bill_std。

用法：extract_std_codes_generic.py <ocr_dir> <前缀,逗号分隔> <来源标签>
"""
import os
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"D:/dsh/计价软件")
DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
BAD = ("按设计图示", "以", "说明", "度", "项目编码", "注：", "注:", "为便于")


def run(ocr_dir: str, prefixes: tuple[str, ...], label: str) -> int:
    txt = [f for f in os.listdir(ocr_dir) if f.endswith(".ocr.txt")][0]
    text = open(os.path.join(ocr_dir, txt), encoding="utf-8").read()
    text = re.sub(r"\n?===== page \d+ =====\n?", "\n", text)
    codes = {}
    for m in re.finditer(r"(?<!\d)(\d{9})\s*([\u4e00-\u9fa5A-Za-z][^\n]{0,24})", text):
        code, name = m.group(1), m.group(2).strip("丨| ")
        if not code.startswith(prefixes):
            continue
        if len(name) <= 1 or name.startswith(BAD):
            name = ""
        codes.setdefault(code, name)
    con = sqlite3.connect(DB)
    cur = con.cursor()
    std = {str(r[0])[:9] for r in cur.execute('SELECT "项目编码" FROM std13_bill')}
    have = {str(r[0])[:9] for r in cur.execute("SELECT 项目编码 FROM std13_bill_std")}
    new = {c: n for c, n in codes.items() if c not in std and c not in have}
    cur.executemany("INSERT OR IGNORE INTO std13_bill_std VALUES (?,?,?)",
                    [(c, n, label) for c, n in sorted(new.items())])
    con.commit()
    total = cur.execute("SELECT COUNT(*) FROM std13_bill_std").fetchone()[0]
    con.close()
    print(f"{label}: 抽到 {len(codes)} 个；已在 std13_bill "
          f"{len([c for c in codes if c in std])} 个；补入 {len(new)} 个；std13_bill_std 合计 {total}")
    for c, n in sorted(new.items())[:8]:
        print("  ", c, n[:20])
    return len(new)


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print(__doc__)
        raise SystemExit(2)
    run(sys.argv[1], tuple(sys.argv[2].split(",")), sys.argv[3])
