# -*- coding: utf-8 -*-
"""金额列缺源门禁：源件没有金额列时，任何「Σ合价 = 表-04」的 PASS 都是假绿。

由来（2026-11-16，W1）：GBQ4 导出件只导清单骨架，综合单价(H)/其中(I)/合价(J)/暂估价(K)
在全部清单行上都是空串。此时若对账器仍输出 PASS，读者会以为「合价对上了」——
实际是两个空集合相等，这种绿比红更危险（今天的假绿都是这个形状）。

判据（两条，缺一不成）：
  ① 缺源即 UNVERIFIED：金额列非空格数 == 0 → 终态 `UNVERIFIED`，**不得 PASS**；
  ② 假绿探测器：终态 PASS 且金额列非空格数 == 0 → 判 `FAKE_GREEN`。

「清单数据行」的硬条件：序号为数字 ∧ 编码 12 位。
不能用「该行有文字」——表头行、页脚行、分部行（整个项目/技术措施项目）都有文字，
而表头行 c7 写着「金额（元）」、c9 写着「合价」，按行扫会把版式文字当成金额。

用法：
    import sys; sys.path.insert(0, "tools/qa")
    from amount_gate import reconcile_verdict, is_fake_green
    reconcile_verdict(rows)   # 'UNVERIFIED' 或 'CHECKABLE'
"""
AMOUNT_COLS = (7, 8, 9, 10)          # H 综合单价 / I 其中 / J 合价 / K 暂估价


def is_boq_row(row):
    """清单数据行：序号是数字且编码是 12 位。"""
    seq = str(row[0]).strip() if len(row) > 0 else ""
    code = str(row[1]).strip() if len(row) > 1 else ""
    return seq.isdigit() and code.isdigit() and len(code) == 12


def amount_filled_count(rows, cols=None):
    """清单数据行上金额列的非空格数。0 表示这份源件没有金额。"""
    cols = AMOUNT_COLS if cols is None else cols
    n = 0
    for row in rows:
        if not is_boq_row(row):
            continue
        for c in cols:
            if c < len(row) and str(row[c]).strip():
                n += 1
    return n


def reconcile_verdict(rows):
    """Σ合价对账的终态。缺源 → UNVERIFIED（不是 PASS，也不是 FAIL）。"""
    return "CHECKABLE" if amount_filled_count(rows) > 0 else "UNVERIFIED"


def is_fake_green(verdict, rows):
    """无金额列却判 PASS —— 假绿。"""
    return str(verdict).strip().upper() == "PASS" and amount_filled_count(rows) == 0


def header_rows(rows):
    """返回表头区行号（0-based）：含「金额（元）」「综合单价」「合价」「暂估价」的那些行。

    实测这两本件是 **三行表头**（r3/r4/r5）：金额区跨两行合并，
    「综合单价」在 H、「合价」在 J、「其中」在 K —— 按两行表头硬编码会错列。
    """
    keys = ("金额（元）", "综合单价", "合价", "暂估价", "其中")
    hits = []
    for i, row in enumerate(rows):
        if is_boq_row(row):
            break                     # 进入数据行就停，表头只在前部
        vals = [str(v).strip() for v in row]
        if any(k in vals for k in keys):
            hits.append(i)
    return hits
