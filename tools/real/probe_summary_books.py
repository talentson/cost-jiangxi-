# -*- coding: utf-8 -*-
"""补齐 30 本构成：4 本汇总级工作簿的单项/项目级金额 + 追加报告第五节。"""
import os
import csv
from decimal import Decimal, ROUND_HALF_UP
from openpyxl import load_workbook

ROOT = r"D:\dsh\计价软件"
BASE = os.path.join(ROOT, "samples", "白改黑")
OUT = os.path.join(ROOT, "out", "real")
Q = Decimal("0.01")


def q(v):
    return Decimal(v).quantize(Q, rounding=ROUND_HALF_UP)


def num(v):
    if v is None:
        return None
    s = str(v).strip().replace(",", "").replace(" ", "")
    try:
        return q(s)
    except Exception:
        return None


def cs(row):
    return ["" if c is None else str(c).strip() for c in row]


targets = {
    "单项_审核书版": os.path.join(BASE, "1、高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程（审核书）",
                          "高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程",
                          "白改黑道路及梧桐大道附属.xlsx"),
    "项目_审核书版": os.path.join(BASE, "1、高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程（审核书）",
                          "高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程（审核）.xlsx"),
    "单项_结算审核版": os.path.join(BASE, "高新区航空小镇基础设施一期工程（结算审核）", "白改黑道路及梧桐大道附属",
                            "白改黑道路及梧桐大道附属.xlsx"),
    "项目_结算审核版": os.path.join(BASE, "高新区航空小镇基础设施一期工程（结算审核）",
                            "高新区航空小镇基础设施一期工程（审核）.xlsx"),
}

rows = []
for tag, p in targets.items():
    if not os.path.exists(p):
        print("!! 缺", tag, p); continue
    wb = load_workbook(p, data_only=True)
    print("=" * 78)
    print("##", tag, wb.sheetnames)
    for sn in wb.sheetnames:
        ws = wb[sn]
        for row in ws.iter_rows(values_only=True):
            c = cs(row)
            txt = " | ".join(x for x in c if x)
            if any(k in txt for k in ("合计", "总造价", "金额")):
                if any(num(x) is not None for x in c):
                    print("   [%s] %s" % (sn, txt[:150]))
                    for x in c:
                        pass
    wb.close()
