# -*- coding: utf-8 -*-
"""核 【费1】『七 工程总造价』的计算表达式里是否带下浮系数（如 *0.945）。"""
import glob
import os
import re
from decimal import Decimal

import openpyxl

Q = Decimal("0.01")
ROOT = r"samples\白改黑\1、高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程（审核书）"


def num(v):
    if v is None:
        return None
    s = str(v).replace(",", "").strip()
    try:
        return Decimal(s).quantize(Q)
    except Exception:
        return None


def main():
    files = sorted(glob.glob(os.path.join(ROOT, "**", "*.xlsx"), recursive=True))
    print("FILES", len(files))
    print("%-16s %-14s %-14s %-8s %s" % ("文件", "送审", "审定", "乘数", "表达式尾部"))
    for p in files:
        wb = openpyxl.load_workbook(p, data_only=True, read_only=True)
        try:
            sn = [s for s in wb.sheetnames if "费1" in s]
            if not sn:
                print("%-16s NO_FEI1 %s" % (os.path.basename(p)[:16], wb.sheetnames))
                continue
            ws = wb[sn[0]]
            got = None
            for row in ws.iter_rows(values_only=True):
                cells = [("" if v is None else str(v).strip()) for v in row]
                if len(cells) > 7 and cells[0] == "七":
                    got = (cells[1], cells[2], num(row[4]), cells[5], num(row[7]))
                    break
            if not got:
                print("%-16s NO_ROW7" % os.path.basename(p)[:16])
                continue
            name, expr_song, song, expr_shen, shen = got
            m = re.search(r"\*\s*([0-9]*\.?[0-9]+)\s*\)\s*\*\s*100%", expr_song or "")
            factor = m.group(1) if m else "?"
            tail = (expr_song or "")[-40:]
            print("%-16s %-14s %-14s %-8s %s" % (os.path.basename(p)[:16], song, shen, factor, tail))
        finally:
            wb.close()


if __name__ == "__main__":
    main()
