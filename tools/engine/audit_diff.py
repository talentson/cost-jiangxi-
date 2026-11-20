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


def _norm_name(name: str) -> str:
    return "".join(ch for ch in (name or "") if ch.isalnum())


def _pair_leftovers(send_bills: list[dict], audit_bills: list[dict]) -> list[tuple[str, dict, dict]]:
    """编码对不上的清单，按名称相似度配对（阈值 85），返回 (basis, send_bill, audit_bill)。"""
    try:
        from rapidfuzz import fuzz
    except Exception:
        fuzz = None
    pairs = []
    used = set()
    for sb in send_bills:
        best, best_score = None, 0
        for i, ab in enumerate(audit_bills):
            if i in used:
                continue
            s1, s2 = _norm_name(sb["name"]), _norm_name(ab["name"])
            if not s1 or not s2:
                continue
            score = fuzz.ratio(s1, s2) if fuzz else (100 if s1 == s2 else 0)
            if score > best_score:
                best, best_score = i, score
        if best is not None and best_score >= 85:
            used.add(best)
            pairs.append(("名称≈", sb, audit_bills[best]))
    return pairs


def diff_projects(send_dir: str, audit_dir: str) -> dict:
    send_bills, audit_bills = _bills(send_dir), _bills(audit_dir)
    send = {b["code"]: _amount(b) for b in send_bills}
    audit = {b["code"]: _amount(b) for b in audit_bills}
    codes = sorted(set(send) | set(audit))
    rows = []
    for c in codes:
        s, a = send.get(c, D(0)), audit.get(c, D(0))
        if s == 0 and a == 0:
            continue
        basis = "同编码" if (c in send and c in audit) else ("仅送审" if c in send else "仅审定")
        rows.append({"code": c, "send": str(s), "audit": str(a), "diff": str(s - a),
                     "basis": basis})
    # 编码对不上的部分，按名称相近再配一层（审减额按配对后重算，并覆盖原来"仅送审/仅审定"行）
    send_only = [b for b in send_bills if b["code"] not in audit]
    audit_only = [b for b in audit_bills if b["code"] not in send]
    paired_codes = {(p[1]["code"], p[2]["code"]) for p in _pair_leftovers(send_only, audit_only)}
    if paired_codes:
        rows = [r for r in rows
                if not (r["code"] in {p[0] for p in paired_codes} and r["basis"] == "仅送审")
                and not (r["code"] in {p[1] for p in paired_codes} and r["basis"] == "仅审定")]
        for sc, ac in sorted(paired_codes):
            s_amt, a_amt = send.get(sc, D(0)), audit.get(ac, D(0))
            rows.append({"code": "%s→%s" % (sc, ac), "send": str(s_amt), "audit": str(a_amt),
                         "diff": str(s_amt - a_amt), "basis": "名称≈"})
    sum_send = sum(send.values(), D(0))
    sum_audit = sum(audit.values(), D(0))
    diff_sum = sum((D(r["diff"]) for r in rows), D(0))
    ok = abs(diff_sum - (sum_send - sum_audit)) <= D("0.01")
    return {"rows": rows, "sum_send": str(sum_send), "sum_audit": str(sum_audit),
            "diff_sum": str(diff_sum), "balanced": ok}
