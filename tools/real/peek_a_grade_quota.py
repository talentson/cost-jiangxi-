# -*- coding: utf-8 -*-
r"""抽查 A 档 5 个专业的样例定额行（只读）。"""
import sqlite3
import sys

CODES = ("A1-1", "A1-100", "A2-1", "A6-1", "A4-1", "A5-1")


def main() -> int:
    c = sqlite3.connect("file:out/sjms_quota.sqlite?mode=ro", uri=True)
    q = ('SELECT 库, 编号, 名称, 单位, 单位系数, "基价", "人工费", "材料费", "机械费", "其他" '
         'FROM quota WHERE 编号=?')
    for code in CODES:
        rows = c.execute(q, (code,)).fetchall()
        if not rows:
            print("%-8s 无此编号" % code)
            continue
        for r in rows:
            print("%-8s %-6s %-22s 单位=%-6s 系数=%-6s 基价=%-9s 人=%-8s 材=%-8s 机=%-8s 其他=%s"
                  % (r[1], r[0], (r[2] or "")[:20], r[3], r[4], r[5], r[6], r[7], r[8], r[9]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
