# -*- coding: utf-8 -*-
"""送审/审定两版对比（2017 基价法）：逐清单审减 + 合计校验，供 CLI/Web 共用。"""
from __future__ import annotations

import os
import sqlite3
from decimal import Decimal

from tools.engine import quota_lib

D = Decimal


def _bills(project_dir: str) -> list[dict]:
    db = os.path.join(project_dir, "project.db")
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    rows = con.execute("SELECT id, code, name, unit, qty FROM boq_item ORDER BY id").fetchall()
    subs: dict[int, list[str]] = {}
    for r in con.execute("SELECT item_id, quota_code FROM boq_subitem ORDER BY id"):
        subs.setdefault(r["item_id"], []).append(r["quota_code"])
    con.close()
    return [{"code": r["code"], "name": r["name"] or "", "unit": r["unit"] or "",
             "qty": D(str(r["qty"] or 0)), "quotas": subs.get(r["id"], [])} for r in rows]


def _amount(bill: dict) -> Decimal:
    total = D(0)
    for q in bill["quotas"]:
        info = quota_lib.lookup(q)
        if info:
            total += D(str(info["base"])) / D(str(info["unit_factor"] or 1)) * bill["qty"]
    return total.quantize(D("0.01"))


def diff_projects(send_dir: str, audit_dir: str) -> dict:
    send = {b["code"]: _amount(b) for b in _bills(send_dir)}
    audit = {b["code"]: _amount(b) for b in _bills(audit_dir)}
    codes = sorted(set(send) | set(audit))
    rows = []
    for c in codes:
        s, a = send.get(c, D(0)), audit.get(c, D(0))
        if s == 0 and a == 0:
            continue
        rows.append({"code": c, "send": str(s), "audit": str(a), "diff": str(s - a)})
    sum_send = sum(send.values(), D(0))
    sum_audit = sum(audit.values(), D(0))
    diff_sum = sum((D(r["diff"]) for r in rows), D(0))
    ok = abs(diff_sum - (sum_send - sum_audit)) <= D("0.01")
    return {"rows": rows, "sum_send": str(sum_send), "sum_audit": str(sum_audit),
            "diff_sum": str(diff_sum), "balanced": ok}
