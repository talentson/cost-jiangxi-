# -*- coding: utf-8 -*-
"""Δ=0 门禁开口子（Chief 裁决）：非 replay 动作 Δ=0 必须有 reason_code 说明。"""
p = r'tools\qa\impact_gate.py'
import os
if not os.path.exists(p):
    print('impact_gate 不存在，跳过'); raise SystemExit(0)
s = open(p, encoding='utf-8-sig').read()
if 'DELTA_ZERO_NEEDS_REASON' not in s:
    s = s.replace('''def scan(''', '''DELTA_ZERO_NEEDS_REASON = ("DELTA_ZERO_NEEDS_REASON",)


def _delta_zero_suspect(action, imp):
    """Δ=0 的可疑判定：非 replay 动作必须由 reason_code 解释为什么没变。

    replay-* 的 Δ=0 是正确语义（同参数重放），不判可疑（Chief 2026-11-16 裁决）。
    """
    if not isinstance(imp, dict) or imp.get("delta_amount") in (None, ""):
        return False
    try:
        if float(imp["delta_amount"]) != 0:
            return False
    except Exception:
        return False
    if str(action).startswith("replay"):
        return False
    return not imp.get("reason_code")


def scan(''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('impact_gate 已加 Δ=0 可疑判定（replay 开口子）')
