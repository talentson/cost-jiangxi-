# -*- coding: utf-8 -*-
"""清洗参考库文本字段里的控制字符（\\x00-\\x1f、\\x7f），避免界面/报表出现乱码方块。"""
from __future__ import annotations

import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
CTRL = re.compile(r"[\x00-\x1f\x7f]")
TARGETS = [("bill_quota_ref_all", "定额名称"), ("bill_quota_ref_all", "项目特征"),
           ("quota", "名称"), ("std13_bill", "项目名称"), ("std17_item_v2", "名称")]


def main() -> int:
    con = sqlite3.connect(DB)
    fixed = 0
    for table, col in TARGETS:
        try:
            rows = con.execute(f'SELECT rowid, "{col}" FROM {table} '
                               f'WHERE "{col}" GLOB \'*[\x01-\x1f\x7f]*\'').fetchall()
        except sqlite3.OperationalError:
            continue
        for rid, val in rows:
            clean = CTRL.sub("", val or "")
            if clean != val:
                con.execute(f'UPDATE {table} SET "{col}"=? WHERE rowid=?', (clean, rid))
                fixed += 1
    con.commit()
    con.close()
    print("清洗字段值", fixed, "处")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
