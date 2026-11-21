# -*- coding: utf-8 -*-
r"""核对「量」的三种口径：表-08 清单量 ｜ 表-09 每单位含量 ｜ 引擎 QuotaItem.qty（只读）。

起因（外援 2026-11-19）：引擎三费只有逐条复算的一半左右，倍数随单位系数变。
本脚本取 nas 样本里三条清单，把三处数字并排：

    清单量（表-08 / 导入后的 bill.qty）
    表-09 每单位含量（源件，若有）
    QuotaItem.qty（attach_quotas 存进去的）
    再乘单位系数后的定额量

用法：python tools\real\probe_quantity_caliber.py
"""
import json
import os
import subprocess
import sys
import tempfile
from decimal import Decimal

WS = r"D:\dsh\计价软件"
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, "tools"))
import sqlite3                                                   # noqa: E402

from tools.pricing_cli import project_from_dict                  # noqa: E402

SAMPLE = os.path.join(WS, "samples", "nas_工程样本", "建筑工程.xls")
CLI = os.path.join(WS, "tools", "pricing_cli.py")
CODES = {"010101003002": ["A1-29", "A1-110"], "010101001001": ["A1-130"]}


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        dst = os.path.join(td, "p.json")
        r = subprocess.run([sys.executable, CLI, "import", SAMPLE, "--out", dst],
                           cwd=WS, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if r.returncode != 0:
            print("import 失败：%s" % r.stderr[-400:])
            return 1
        proj, _c, _s = project_from_dict(json.loads(open(dst, encoding="utf-8").read()))

    con = sqlite3.connect("file:out/sjms_quota.sqlite?mode=ro", uri=True)
    for unit in proj.units:
        for sec in unit.sections:
            for bill in sec.bills:
                if bill.code not in CODES:
                    continue
                print("清单 %s  名称=%s  工程量=%s %s" % (bill.code, bill.name, bill.qty, bill.unit))
                for q in bill.quotas:
                    if q.no not in CODES[bill.code]:
                        continue
                    row = con.execute(
                        'SELECT 名称, 单位, 单位系数, "基价" FROM quota WHERE 库=? AND 编号=? LIMIT 1',
                        ("tj2005", q.no)).fetchone()
                    if not row:
                        print("   %-8s 库内无此编号" % q.no)
                        continue
                    qn, qu, f, base = row
                    f = f or 0
                    print("   %-8s %-26s 定额单位=%-4s 系数=%-7s 基价=%s"
                          % (q.no, (qn or "")[:24], qu, f, base))
                    print("        QuotaItem.qty=%s（=清单量×含量）  清单量=%s  反推含量=%s"
                          % (q.qty, bill.qty,
                             (q.qty / bill.qty) if bill.qty else "—"))
                    if f:
                        print("        ÷系数后定额量=%s   ← 若 qty 已是定额单位，这一步就是多除"
                              % (q.qty / Decimal(str(f))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
