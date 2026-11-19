# -*- coding: utf-8 -*-
"""审减对比导出：把 diff_projects 的结果写成 xlsx（含合计与校验行）。"""
from __future__ import annotations

import datetime
import os

import openpyxl

from tools.engine.audit_diff import diff_projects


def export_audit_xlsx(send_dir: str, audit_dir: str, out_path: str | None = None) -> str:
    r = diff_projects(send_dir, audit_dir)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "审减对比"
    ws.append(["清单编码", "送审合价", "审定合价", "审减额"])
    for row in r["rows"]:
        ws.append([row["code"], float(row["send"]), float(row["audit"]), float(row["diff"])])
    ws.append(["合计", float(r["sum_send"]), float(r["sum_audit"]), float(r["diff_sum"])])
    ws.append(["校验", "", "", "Σ逐条=合计差：%s（差 %s）"
               % ("PASS" if r["balanced"] else "FAIL", r["diff_sum"])])
    out = out_path or os.path.join(audit_dir, "out",
                                   "审减对比_%s.xlsx" % datetime.date.today().strftime("%Y%m%d"))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    wb.save(out)
    return out
