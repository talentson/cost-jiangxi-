# -*- coding: utf-8 -*-
"""2017 试算工程出件：project.db（清单+子目）→ 2017 基价法 → 表-04 / 表-08 xlsx。

只读 project.db；输出到 <dir>/reports/。不写回工程库，不改口径。
"""
from __future__ import annotations

import os
import sqlite3
import sys
from decimal import Decimal, ROUND_HALF_UP

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if WS not in sys.path:
    sys.path.insert(0, WS)

import openpyxl  # noqa: E402
from openpyxl.styles import Font  # noqa: E402

from tools.engine.pricing import price_std17_project  # noqa: E402
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit  # noqa: E402

D0 = Decimal("0.01")


def q2(x: Decimal) -> Decimal:
    return Decimal(x).quantize(D0, rounding=ROUND_HALF_UP)


def load_project(db_path: str) -> Project:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        items = con.execute(
            'SELECT id, code, name, unit, qty, feature, ref_price, ref_amount FROM boq_item ORDER BY id'
        ).fetchall()
        subs = {}
        for r in con.execute("SELECT item_id, quota_code FROM boq_subitem ORDER BY id"):
            subs.setdefault(r["item_id"], []).append(r["quota_code"])
        bills = []
        for r in items:
            amount = Decimal(str(r["ref_amount"] or 0))
            price = Decimal(str(r["ref_price"] or 0))
            bill = BillItem(code=r["code"], name=r["name"] or "", feature=r["feature"] or "",
                            unit=r["unit"] or "", qty=Decimal(str(r["qty"] or 0)),
                            price=price, amount=amount)
            for code in subs.get(r["id"], []):
                bill.quotas.append(QuotaItem(no=code, name="", unit=r["unit"] or "",
                                             qty=Decimal(str(r["qty"] or 0)),
                                             price=Decimal("0"), amount=Decimal("0")))
            bills.append(bill)
    finally:
        con.close()
    name = os.path.basename(os.path.dirname(os.path.abspath(db_path)))
    return Project(name=name, units=[Unit(name="单位工程", sections=[Section(name="分部分项", bills=bills)])])


def write_reports(project: Project, price, outdir: str) -> tuple[str, str]:
    os.makedirs(outdir, exist_ok=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "表-04 单位工程汇总"
    ws["A1"] = "表-04 单位工程造价汇总表（2017 定额基价法·试算）"
    ws["A1"].font = Font(bold=True, size=12)
    ws.append([])
    ws.append(["序号", "汇总内容", "金额(元)"])
    rows = [("一", "分部分项工程费", price.fee.get("分部分项")),
            ("二", "措施项目费", price.fee.get("措施")),
            ("三", "其他项目费", price.fee.get("其他")),
            ("四", "规费", price.fee.get("规费")),
            ("五", "税金", price.fee.get("税金")),
            ("六", "工程总造价", price.fee.get("总造价"))]
    for seq, label, amount in rows:
        ws.append([seq, label, float(amount or 0)])
    p04 = os.path.join(outdir, "表-04_2017试算.xlsx")
    wb.save(p04)

    wb2 = openpyxl.Workbook()
    ws2 = wb2.active
    ws2.title = "表-08 分部分项"
    ws2.append(["序号", "项目编码", "项目名称", "项目特征", "计量单位", "工程量",
                "综合单价", "合价", "定额子目"])
    total = Decimal("0")
    priced = 0
    for i, bill in enumerate((b for u in project.units for s in u.sections for b in s.bills), 1):
        amount = Decimal("0")
        qcodes = []
        for quota in bill.quotas:
            qcodes.append(quota.no)
            # 综合单价按基价法：用 2017 基价/单位系数 × 数量
            from tools.engine import quota_lib
            q = quota_lib.lookup(quota.no)
            if q:
                amount += Decimal(q["base"]) / Decimal(q["unit_factor"] or 1) * bill.qty
        if not bill.quotas:
            ws2.append([i, bill.code, bill.name, bill.feature[:120], bill.unit,
                        float(bill.qty), "未组价", "未组价", "无定额子目"])
            continue
        amount = q2(amount)
        priced += 1
        total += amount
        unit_price = q2(amount / bill.qty) if bill.qty else Decimal("0")
        ws2.append([i, bill.code, bill.name, bill.feature[:120], bill.unit, float(bill.qty),
                    float(unit_price), float(amount), ",".join(qcodes)])
    p08 = os.path.join(outdir, "表-08_2017试算.xlsx")
    wb2.save(p08)
    print("已组价清单:", priced, "/", price.bills)
    return p04, p08


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("用法: python tools/engine/proj2017_report.py <project_dir>")
        return 2
    proj_dir = argv[1]
    project = load_project(os.path.join(proj_dir, "project.db"))
    price = price_std17_project(project, "建筑工程")
    outdir = os.path.join(proj_dir, "reports")
    p04, p08 = write_reports(project, price, outdir)
    print("清单数:", price.bills, "缺失:", len(price.missing))
    print("fee:", {k: str(v) for k, v in price.fee.items()})
    print("恒等式差:", price.check())
    print("表-04:", p04)
    print("表-08:", p08)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
