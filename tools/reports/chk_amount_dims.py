# -*- coding: utf-8 -*-
"""出件「量纲尺子」横向扫描：凡由单价派生的金额，必须是 单价 × 量；凡合计，必须是 Σ明细。

来由（2026-11-16）：表-09 曾把 `up.金额`（子目综合单价）当合价求和，小计印成 443.84
（正确 1,331.52）。这类缺陷的结构是「单价当合价」——只要量纲错，数字看起来仍然合理，
门禁里那种"金额出现在 PDF 里"的断言抓不到它。所以用同一把尺子把每张出金额的表都量一遍。

判据（每张表一条，尺子统一）：
  表-05  价差合计 = 价差单价 × 数量；合计行 = Σ明细
  表-08  合价 = 综合单价 × 工程量；合计行 = A + B（单价措施 B 单独成行，量=1）
  表-09  由 chk_t09_reconcile.py 负责（Σ子目单价×子目量 ÷ 清单量 = 综合单价）；本脚本只引用结论
  表-10  核减合计 = Σ(核减单价 × 审定工程量)；并报告「不含量差」的差额（Σdelta − 上式）
  表-11  金额 = 计算基础 × 费率 ÷ 100；合计行 = Σ明细
  审减对比 审减额 = 送审金额 − 审定金额；核减单价 = 送审单价 − 审定单价；合计 = Σ审减额
  结算汇总 总造价 = 一+二+三+四+五+六；每行审减额 = 送审 − 审定；审减率 = 审减额 ÷ 送审
  表-01  无金额列（断言行内不出现 Decimal）

容差 0.01（两位小数）；差额只报「超容差」的行。退出码：0 全过 / 1 有超差 / 2 数据缺失。

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\reports\\chk_amount_dims.py
"""

import io
import json
import os
import sys
from decimal import Decimal as D, ROUND_HALF_UP

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(WS, "tools", "engine"))

TOL = D("0.01")
OK, BAD, NA = [], [], []


def q2(v):
    return D(str(v)).quantize(D("0.01"), rounding=ROUND_HALF_UP)


def dec(v):
    return D(str(v)) if v not in (None, "") else D("0")


def chk(name, cond, detail=""):
    (OK if cond else BAD).append(name)
    print("%-58s %s %s" % (name, "PASS" if cond else "FAIL", "" if cond else detail))


def na(name, why):
    NA.append(name)
    print("%-58s N/A  %s" % (name, why))


def selftest():
    """C8 自测：证明这三条判据**能绿也能红**（只验算术，不验取数）。

    今天所有假绿都出在"判据只会红、或只会绿"；一条没绿过的判据不能算判据。
    """
    a1, a2 = D("200.00"), D("50.00")
    b1 = D("40.00")
    rates = [D("9.43"), D("4.04"), D("4.16")]
    fr = (D("20") + D("5") + D("1")) / 100      # 仅为自测取的合成费率

    def run(b1v):
        base = a1 + b1v
        c = q2(sum((base * r / 100 for r in rates), D("0")))
        i = q2((a1 + a2 + b1v) * fr)
        return q2(base), c, i, q2(c + i)

    b, c, i, tot = run(b1)
    b0, c0, i0, tot0 = run(D("0"))
    ok_consist = (abs(q2(a1 + b1) - b) <= TOL
                  and abs(q2(sum((b * r / 100 for r in rates), D("0"))) - c) <= TOL
                  and abs(q2((a1 + a2 + b1) * fr) - i) <= TOL)
    ok_detect = (c0 < c and i0 < i and tot0 < tot)     # 漏 B1 必须导致三者同时变小
    print("SELFTEST C8 一致值 → 绿：%s ｜ 漏 B1 → 三者变小：%s（C %s→%s ｜ I %s→%s ｜ 合 %s→%s）"
          % (ok_consist, ok_detect, c0, c, i0, i, tot0, tot))
    print("AMOUNT_DIMS_SELFTEST=%s" % ("PASS" if ok_consist and ok_detect else "FAIL"))
    return 0 if ok_consist and ok_detect else 1


def main():
    import gen_caliber_reports as G
    d = G.collect()
    h = G.sha8(G.payload_of(d))
    core = d["core"]
    print("量纲尺子扫描（数据 hash=%s，容差 %s）\n" % (h, TOL))

    # ---------------- 表-05：价差合计 = 价差单价 × 数量
    rows, _ = G.rows_t05("2013", d, h)
    mats = core["materials"]
    bad = []
    for m, row in zip(mats, rows):
        want = q2(dec(m["diff"]) * dec(m["qty"]))
        got = q2(dec(m["diff_amount"]))
        if abs(want - got) > TOL:
            bad.append("%s 差 %s×%s=%s 表内=%s" % (m["name"], m["diff"], m["qty"], want, got))
    tot_row = q2(dec(rows[-1][7]))
    tot_sum = q2(sum((dec(m["diff_amount"]) for m in mats), D("0")))
    chk("表-05 行级 价差合计 = 价差单价 × 数量（%d 行）" % len(mats), not bad, "; ".join(bad[:3]))
    chk("表-05 合计行 = Σ明细", abs(tot_row - tot_sum) <= TOL,
        "合计=%s Σ=%s" % (tot_row, tot_sum))

    # ---------------- 表-08：合价 = 综合单价 × 工程量
    rows8, _ = G.rows_t08("2013", d, h)
    items = core["items"]
    bad = []
    for it, row in zip(items, rows8):
        want = q2(dec(it["unit_price"]) * dec(it["qty"]))
        got = q2(dec(it["amount"]))
        if abs(want - got) > TOL:
            bad.append("%s %s×%s=%s 表内=%s"
                       % (it["code"], it["unit_price"], it["qty"], want, got))
    chk("表-08 行级 合价 = 综合单价 × 工程量（%d 行）" % len(items), not bad, "; ".join(bad[:3]))
    if core.get("B") is None or str(rows8[-1][6]) == "缺源·不出数":
        na("表-08 合计行 = A + B", "单价措施费缺源（无 project_summary 行），合计不出数")
    else:
        tot8 = q2(dec(rows8[-1][6]))
        want8 = q2(dec(core["A"]) + dec(core["B"]))
        chk("表-08 合计行 = A + B", abs(tot8 - want8) <= TOL,
            "合计=%s A+B=%s" % (tot8, want8))

    # ---------------- 表-11：金额 = 计算基础 × 费率 ÷ 100
    rows11, _ = G.rows_t11("2013", d, h)
    ms = core["measures"]
    bad = []
    for m, row in zip(ms, rows11):
        if m.get("amount") is None or m.get("base") is None:
            continue
        want = q2(dec(m["base"]) * dec(m["rate"]) / D("100"))
        got = q2(dec(m["amount"]))
        if abs(want - got) > TOL:
            bad.append("%s %s×%s%%=%s 表内=%s"
                       % (m["name"], m["base"], m["rate"], want, got))
    chk("表-11 行级 金额 = 计算基础 × 费率（%d 项）" % len(ms), not bad, "; ".join(bad[:3]))
    if core.get("measures_total") is None:
        na("表-11 合计行 = Σ明细", "措施基数缺源（无单价措施人工汇总行），合计不出数")
    else:
        tot11 = q2(dec(rows11[-1][5]))
        chk("表-11 合计行 = Σ明细",
            abs(tot11 - q2(dec(core["measures_total"]))) <= TOL,
            "合计=%s measures_total=%s" % (tot11, core["measures_total"]))

    # ---------------- 表-10：核减合计 = Σ(核减单价 × 审定工程量)，并报告「不含量差」
    rows10, _ = G.rows_t10("2013", d, h)
    pr = [x for x in d["rows12"] if abs(dec(x["reduce_price"])) > 0]
    if pr:
        want10 = q2(sum((dec(x["reduce_price"]) * dec(x["qty_to"]) for x in pr), D("0")))
        got10 = q2(dec(rows10[-1][5]))
        chk("表-10 核减合计 = Σ(核减单价 × 审定工程量)", abs(want10 - got10) <= TOL,
            "合计=%s 期望=%s" % (got10, want10))
        sum_delta = q2(sum((dec(x["delta"]) for x in d["rows12"]), D("0")))
        print("      提示：表-10 只按单价核减求和，不含工程量为零的量差；"
              "Σdelta(含量差)=%s，两者差 %s" % (sum_delta, q2(sum_delta - got10)))
    else:
        na("表-10 核减合计", "本轮无单价调整行")

    # ---------------- 审减对比：审减额 = 送审 − 审定；核减单价 = 送审单价 − 审定单价
    # 判据一律读**渲染后的列**（rows12 的第 11 列 / 第 8 列），不读源数据 delta：
    # delta 是 审定−送审（核减为负），出件按「送审−审定」印正数，两者符号本就相反。
    rows12, _ = G.rows_compare12("2013", d, h)
    bad_mag, bad_sign = [], []
    for x, row in zip(d["rows12"], rows12):
        want_d = q2(dec(x["amount_from"]) - dec(x["amount_to"]))
        want_p = q2(dec(x["price_from"]) - dec(x["price_to"]))
        got_d, got_p = q2(dec(row[11])), q2(dec(row[8]))
        if abs(want_d - got_d) > TOL:
            bad_mag.append("%s 审减额 期望%s 件内%s" % (x["code"], want_d, got_d))
        elif want_d and (want_d > 0) != (got_d > 0):
            bad_sign.append("%s 期望%s 件内%s" % (x["code"], want_d, got_d))
        if abs(want_p - got_p) > TOL:
            bad_mag.append("%s 核减单价 期望%s 件内%s" % (x["code"], want_p, got_p))
    chk("审减对比 行级 审减额/核减单价 = 送审 − 审定（%d 行）" % len(d["rows12"]),
        not bad_mag, "; ".join(bad_mag[:3]))
    chk("审减对比 行级 审减额符号 = 结算汇总同一约定（正数＝核减）", not bad_sign,
        "反号：%s" % "; ".join(bad_sign[:3]))
    tot12 = q2(dec(rows12[-1][11]))
    want12 = q2(sum((dec(x["amount_from"]) - dec(x["amount_to"])
                     for x in d["rows12"]), D("0")))
    chk("审减对比 合计 = Σ(送审 − 审定)", abs(tot12 - want12) <= TOL,
        "合计=%s Σ=%s" % (tot12, want12))

    # ---------------- C5 同一列名不得一正一负（正式判据，不只留在核对里）
    # 规则：凡列名含「审减额」「核减」的金额列，值一律 ≥ 0（正数＝核减）。
    # 复审对比不在此列：它的列名是「本轮增减／累计审减」，增减本身允许为负，符号是语义的一部分。
    import caliber_profile as CP
    bad = []
    for key in ("表-10", "审减对比", "结算汇总"):
        heads_k = CP.headers_of("2013", key)
        rows_k, _e = G.BUILDERS[key]("2013", d, h)
        for row in rows_k:
            for hd, v in zip(heads_k, row):
                if ("审减额" in hd or "核减" in hd) and isinstance(v, D) and v < 0:
                    bad.append("%s·%s = %s" % (key, hd, v))
    chk("C5 同名列符号约定：审减额/核减类列一律 ≥ 0（正数＝核减）", not bad,
        "; ".join(bad[:4]))

    # ---------------- C6 表下注必须带"口径差"说明（防两张表被读者相减当差错）
    notes12 = G.table_notes("2013", "审减对比", d)
    notesS = G.table_notes("2013", "结算汇总", d)
    notes10 = G.table_notes("2013", "表-10", d)
    chk("C6 审减对比/结算汇总/表-10 表下注齐（各 1 条）",
        len(notes12) == 1 and len(notesS) == 1 and len(notes10) == 1,
        "n=%d/%d/%d" % (len(notes12), len(notesS), len(notes10)))
    want_gap = G.fm(q2(sum((dec(x["amount_from"]) - dec(x["amount_to"])
                            for x in d["rows12"]), D("0"))))
    chk("C6 注里的分部分项口径 = 分部分项审减（现算，不写死）", want_gap in notes12[0],
        "注=%s 期望含=%s" % (notes12[0][:60], want_gap))

    # ---------------- 结算汇总：总造价 = 一+二+三+四+五+六；行审减额与审减率
    t1, t2 = d["t1"], d["t2"]
    for tag, t in (("送审", t1), ("审定", t2)):
        keys = [k for k in ("A", "B", "C", "O", "I", "K") if k in t]
        if t.get("M") is None:
            # 总造价缺源时**没有可复算的对象**：记 N/A，不许拿部分项相加去比 0（那是假绿）
            na("结算汇总 %s 总造价 = %s" % (tag, "+".join(keys)),
               "总造价缺源（%s），无可复算对象" % ",".join(t.get("缺源") or []))
            continue
        s = sum((dec(t[k]) for k in keys), D("0"))
        chk("结算汇总 %s 总造价 = %s" % (tag, "+".join(keys)),
            abs(q2(s) - q2(dec(t["M"]))) <= TOL, "Σ=%s M=%s" % (q2(s), q2(dec(t["M"]))))
    rowsS, _ = G.rows_summary("2013", d, h)
    bad = []
    for row in rowsS:
        if not isinstance(row[3], D) or not isinstance(row[4], D):
            continue
        a, b, dd, rate = row[3], row[4], row[5], row[6]
        if abs(q2(a - b) - q2(dd)) > TOL:
            bad.append("%s 审减额 %s−%s≠%s" % (row[1], a, b, dd))
        if a and abs(q2(dd / a * 100) - q2(rate)) > TOL:
            bad.append("%s 审减率 %s≠%s" % (row[1], q2(dd / a * 100), rate))
    chk("结算汇总 行审减额/审减率 = 送审 − 审定", not bad, "; ".join(bad[:3]))

    # ---------------- 表-01：无金额
    rows1, _ = G.rows_t01("2013", d, h)
    has_num = [k for k, v in rows1 if isinstance(v, D)]
    chk("表-01 无金额列（口径说明表）", not has_num, "数值项=%s" % has_num)

    # ---------------- C7 总造价可溯源（2026-11-16 Chief 定，比其余判据都重要）
    # 现有判据全绿而编造值在件里，原因就是它们只验"算得对"、不验"数从哪来"。
    SRC = getattr(G.settle, "SOURCES", {}) or {}
    miss = [k for k in ("B", "B1", "O") if SRC.get(k, {}).get("值") is None]
    t1x = d["t1"]
    chk("C7 缺源项（%s）↔ 总造价不出数" % (",".join(miss) or "无"),
        bool(miss) == (t1x.get("M") is None),
        "缺源=%s M=%s" % (miss, t1x.get("M")))
    _rowsS, _ = G.rows_summary("2013", d, h)
    _mrow = [r for r in _rowsS if "总造价" in str(r[1])]
    if _mrow:
        _got = str(_mrow[0][3])
        chk("C7 结算汇总总造价行：无源时写「缺源·不出数」，不写 0",
            (t1x.get("M") is None) == (_got == "缺源·不出数"), "件内=%s" % _got)
    else:
        na("C7 结算汇总总造价行", "行未被找到")

    # ---------------- C8 总价措施/规费的基数必须含 B1（单价措施人工）
    # 由来（Chief 2026-11-16）：引擎把 sources 当数值通道，B1 恒为 "0"，
    # 于是 C=(A1+B1)×费率、I=(A1+A2+B1)×费率 少了一个真实存在的量——
    # 而它写的是 0，常量扫描与总量门禁都抓不到。这三条直接验基数与金额。
    _ms = core.get("measures") or []
    _b1 = d["t1"].get("B1")
    _r = G.engine.R["2013"]
    if _b1 is None:
        na("C8a 总价措施基数 = A1 + B1", "B1 缺源，C 不出数（正确行为）")
        na("C8b C = Σ(基数 × 费率)", "B1 缺源，C 不出数")
        na("C8c I = (A1+A2+B1) × 规费费率", "B1 缺源，I 不出数")
    else:
        _a1, _a2 = dec(d["t1"]["A1"]), dec(d["t1"]["A2"])
        _want_base = q2(_a1 + _b1)
        _bad = [m["name"] for m in _ms if abs(dec(m["base"]) - _want_base) > TOL]
        chk("C8a 总价措施基数 = A1 + B1（%d 项）" % len(_ms), not _bad,
            "基数不符=%s 期望=%s" % (_bad[:3], _want_base))
        _wantC = q2(sum((dec(m["base"]) * dec(m["rate"]) / D("100") for m in _ms), D("0")))
        chk("C8b C = Σ(基数 × 费率)", abs(_wantC - dec(d["t1"]["C"])) <= TOL,
            "件内=%s 期望=%s" % (d["t1"]["C"], _wantC))
        _fr = (D(str(_r["社保"])) + D(str(_r["公积金"])) + D(str(_r["排污"]))) / 100
        _wantI = q2((_a1 + _a2 + _b1) * _fr)
        chk("C8c I = (A1+A2+B1) × 规费费率", abs(_wantI - dec(d["t1"]["I"])) <= TOL,
            "件内=%s 期望=%s" % (d["t1"]["I"], _wantI))

    # ---------------- C0 文档与脚本不漂移：06 文档 §17 的判据行数必须等于脚本判据条数
    # 判据写进文档的第二天就会和脚本对不上：脚本加了一条、文档没加（下一个人以为没这条），
    # 或者文档删了一条、脚本还在红（下一个人找不到依据）。这条元判据专门判它。
    # 范围＝§17 这一段（到下一个二级标题为止）：2026-11-16 新增 §18「出件级别的定义」里也有
    # 编号表，按「从 §17 到文末」数会把 §18 的 4 条算进来（26≠22，红过一次）。
    import re
    # 判据条数 = 通过 + 失败 + N/A：N/A 是「这条判了，但本批没有可判对象」，
    # 不是「没有这一条」；把它排除在计数外会让文档与脚本永远差几个数（今天正是如此）。
    n_script = len(OK) + len(BAD) + len(NA)
    doc = os.path.join(WS, "06-使用与界面.md")
    n_doc = -1
    if os.path.exists(doc):
        _t = io.open(doc, encoding="utf-8").read()
        _i = _t.find("## 17. 出件金额量纲判据")
        if _i >= 0:
            _j = _t.find("\n## ", _i + 8)          # §17 段末（下一个二级标题）
            _seg = _t[_i:_j] if _j > _i else _t[_i:]
            n_doc = len([ln for ln in _seg.splitlines()
                         if re.match(r"^\|\s*\d+\s*\|", ln)])
    chk("C0 06 文档 §17 判据条数 = 本脚本判据条数（%d）" % n_script, n_doc == n_script,
        "文档 %d 条 / 脚本 %d 条（改一处必须同步另一处）" % (n_doc, n_script))

    print("\nAMOUNT_DIMS=%s pass=%d fail=%d na=%d"
          % ("PASS" if not BAD else "FAIL", len(OK), len(BAD), len(NA)))
    print("效力：自洽性检查（件内恒等式与量纲关系）——各项对得上，不等于金额来源正确。")
    return 0 if not BAD else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    sys.exit(main())
