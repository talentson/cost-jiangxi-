# -*- coding: utf-8 -*-
"""汇总交付工作簿：主表 + 下浮率 + 三价异常 + 单方指标 + 台账。"""
from __future__ import annotations

import os
import shutil
import sys

sys.stdout.reconfigure(encoding="utf-8")
import openpyxl

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
BASE = os.path.join(ROOT, "造价资料采集-江西", "00_清单")
OUT = os.path.join(BASE, "景德镇造价资料总报告.xlsx")
SRC = [("项目主表.xlsx", None), ("已获原件控制价对比.xlsx", None),
       ("分部分项清单明细.xlsx", ["全部清单明细", "综合单价分析", "文本流清单", "文本流单价分析"]),
       ("成套完整性报表.xlsx", None), ("清单单价对照表.xlsx", None),
       ("材料价格三方对比.xlsx", None),
       ("单方造价指标.xlsx", None), ("江西造价资料采集_总清单.xlsx", ["总清单"])]


def main() -> int:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for fname, only in SRC:
        path = os.path.join(BASE, fname)
        if not os.path.isfile(path):
            continue
        src = openpyxl.load_workbook(path)
        for name in src.sheetnames:
            if only and name not in only:
                continue
            ws = src[name]
            new = wb.create_sheet(("%s-%s" % (fname.split('.')[0][:8], name))[:31])
            for row in ws.iter_rows(values_only=True):
                new.append(list(row))
            for col, dim in ws.column_dimensions.items():
                new.column_dimensions[col].width = dim.width
            new.freeze_panes = ws.freeze_panes
    wb.save(OUT)
    print("合并 %d 个 sheet → %s" % (len(wb.sheetnames), OUT))
    print(wb.sheetnames)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
