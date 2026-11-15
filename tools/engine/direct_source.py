# -*- coding: utf-8 -*-
"""直价计费「表-04 汇总层取数 + 明细层复算资格」判据（唯一实现）。

2026-11-10 第二版，按 Chief 契约重写：
  1) 总额五个组成部分一律从 project_summary（表-04 汇总行）取：
     分部分项（分部分项工程量清单计价合计）／措施项目合计／规费／税金／工程总造价；
     汇总行缺失 → 不得出总造价（TOTAL_UNVERIFIED、exit 2、不写 fee_result）。
  2) 明细表（measure_item／fee_item／boq_item）只用于「能否复算」判定（有无基数/费率、
     量×单价/合价是否相符），**绝不用于替代汇总金额**；但汇总有金额而明细整表/整行缺失时，
     无法判定能否复算 → 同样拒出。
  3) 「其他项目 = 0」必须由解析器显式落一行（源行金额为空 → 0），不得用「表不存在」当 0。
  4) 行在但金额为空（模板空行）按 0；明细与汇总金额不一致只标待核实（表-04 含单价措施等
     口径差），不代改源值。

cli.compute_direct 与 interface/p5_from_project.load_direct 共用本模块。
"""

# 表-04 汇总行：规范标签（解析器可能带「（源行金额为空 → 0）」后缀）
LBL_A = ("分部分项工程量清单计价合计",)
LBL_M = ("措施项目合计", "措施项目费合计")
LBL_I = ("规费", "规费合计")
LBL_K = ("税金", "税金合计")
LBL_O = ("其他项目清单计价合计", "其他项目费合计", "其他项目合计")
LBL_T = ("工程总造价", "总造价")


def _base(label):
    """去掉解析器标注后缀，便于匹配。"""
    return (label or "").split("（源行金额为空")[0].strip()


def _pick(summary, labels):
    for label, amt in summary:
        if _base(label) in labels:
            return label, amt
    return None, None


def _pick_o(summary):
    for label, amt in summary:
        b = _base(label)
        if b in LBL_O:
            return label, amt
        if "其他项目" in b and "合计" in b:
            return label, amt
    return None, None


def _pick_t(summary):
    for label, amt in summary:
        b = _base(label)
        if b in LBL_T or "工程总造价" in b:
            return label, amt
    return None, None


def facts(con, D):
    """只读源表事实（金额保留原始 Decimal；None 单独保留，不在这里当 0）。"""
    summary = [(r[0] or "", r[1]) for r in con.execute(
        "select label, amount from project_summary order by id")]

    boq_rows = con.execute("select count(*) from boq_item").fetchone()[0]
    boq_sum = D(0)
    boq_blank = 0
    for r in con.execute("select ref_amount, ref_price, qty from boq_item"):
        if r[0] is not None:
            boq_sum += D(r[0])
        elif r[1] is not None and r[2] is not None:
            boq_sum += D(r[1]) * D(r[2])
        else:
            boq_blank += 1

    mcols = {x[1] for x in con.execute("PRAGMA table_info(measure_item)")}
    mq = ("select amount from measure_item where level in (1,2)"
          if "level" in mcols else "select amount from measure_item")
    m_amounts = [r[0] for r in con.execute(mq)]
    m_sum = sum((D(x) for x in m_amounts if x is not None), D(0))
    m_null = sum(1 for x in m_amounts if x is None)

    fees = [dict(r) for r in con.execute("select name,base,rate,amount from fee_item")]
    gf = next((f for f in fees if (f["name"] or "").strip() in LBL_I), None)
    tax = next((f for f in fees if (f["name"] or "").strip() in LBL_K), None)
    other_rows = con.execute("select count(*) from other_item").fetchone()[0]

    # 工程身份：下浮登记按 工程名/道路 匹配
    proj = {"name": "", "road": ""}
    try:
        row = con.execute("select * from project limit 1").fetchone()
        if row is not None:
            keys = row.keys()
            proj["name"] = row["name"] or ""
            proj["road"] = (row["road"] or "") if "road" in keys else ""
    except Exception:
        pass
    return {"summary": summary, "boq_rows": boq_rows, "boq_sum": boq_sum,
            "boq_blank": boq_blank,
            "measure_rows": len(m_amounts), "measure_sum": m_sum, "measure_null": m_null,
            "gf": gf, "tax": tax, "other_rows": other_rows, "project": proj}


def evaluate(f, D, money):
    """返回汇总层金额 + 缺源清单 + 明细差异 + 税金复算资格。"""
    summary = f["summary"]
    lack, src, notes = [], {}, []

    def mark(key, ok, basis):
        src[key] = {"有源": bool(ok), "依据": basis}
        if not ok:
            lack.append("%s（%s）" % (key, basis))

    # ---- 汇总层五行（金额只从这里取）----
    a_lbl, a_raw = _pick(summary, LBL_A)
    m_lbl, m_raw = _pick(summary, LBL_M)
    i_lbl, i_raw = _pick(summary, LBL_I)
    k_lbl, k_raw = _pick(summary, LBL_K)
    t_lbl, t_raw = _pick_t(summary)
    o_lbl, o_raw = _pick_o(summary)

    def amount_of(label, raw, key, zero_ok=False):
        if label is None:
            mark(key, False, "表-04 汇总行缺失")
            return D(0)
        if raw is None:
            if zero_ok:
                mark(key, True, "表-04「%s」源行金额为空 → 0（显式行）" % _base(label))
                return D(0)
            mark(key, False, "表-04「%s」金额为空，无法确定其中金额" % _base(label))
            return D(0)
        mark(key, True, "表-04「%s」= %s" % (_base(label), money(raw)))
        return D(raw)

    A = amount_of(a_lbl, a_raw, "一 分部分项")
    M = amount_of(m_lbl, m_raw, "三 措施项目")
    I = amount_of(i_lbl, i_raw, "五 规费")
    K = amount_of(k_lbl, k_raw, "六 税金")
    O = amount_of(o_lbl, o_raw, "四 其他项目", zero_ok=True)

    # 工程总造价（源表）仅用于对账/混口径检测；缺失同样拒出
    if t_lbl is None:
        mark("七 工程总造价(源表)", False, "表-04 汇总行缺失")
        source_total = None
    elif t_raw is None:
        mark("七 工程总造价(源表)", False, "表-04「工程总造价」金额为空")
        source_total = None
    else:
        mark("七 工程总造价(源表)", True, "表-04「工程总造价」= %s" % money(t_raw))
        source_total = D(t_raw)

    # ---- 明细层：只判「能否复算」，但汇总有金额而明细缺失 → 拒出 ----
    if A > 0 and f["boq_rows"] <= 0:
        mark("一 分部分项明细", False, "表-04 有金额但 boq_item 无清单明细，无法判定能否复算")
    elif A > 0:
        mark("一 分部分项明细", True, "boq_item %d 行%s" % (
            f["boq_rows"], "（%d 行量/价皆空，未计入）" % f["boq_blank"] if f["boq_blank"] else ""))
    if M > 0 and f["measure_rows"] <= 0:
        mark("三 措施明细", False, "表-04 措施有金额但 measure_item 无明细，无法判定能否复算")
    elif M > 0:
        mark("三 措施明细", True, "measure_item %d 行" % f["measure_rows"])
    if I > 0 and f["gf"] is None:
        mark("五 规费明细", False, "表-04 规费有金额但 fee_item 规费行缺失，无法判定能否复算")
    if K > 0 and f["tax"] is None:
        mark("六 税金明细", False, "表-04 税金有金额但 fee_item 税金行缺失，无法判定能否复算")

    # ---- 明细 vs 汇总差异：只标待核实，不代改源值 ----
    def dif(name, summ, detail):
        if summ is None or detail is None:
            return
        d = D(detail) - D(summ)
        if abs(d) > D("0.01"):
            notes.append("%s 表-04 %s ≠ 明细合计 %s（差 %s）"
                         % (name, money(summ), money(detail), money(d)))

    dif("分部分项", A if a_raw is not None else None, f["boq_sum"])
    dif("措施", M if m_raw is not None else None, f["measure_sum"])
    if f["gf"] is not None and f["gf"]["amount"] is not None:
        dif("规费", I if i_raw is not None else None, f["gf"]["amount"])
    if f["tax"] is not None and f["tax"]["amount"] is not None:
        dif("税金", K if k_raw is not None else None, f["tax"]["amount"])

    # ---- 税金复算资格：明细行有基数+费率、税基=一+三+四+五、基数×费率=汇总金额 ----
    tax_base_src = (D(f["tax"]["base"]) if f["tax"] is not None
                    and f["tax"]["base"] is not None else None)
    tax_rate_src = (D(f["tax"]["rate"]) if f["tax"] is not None
                    and f["tax"]["rate"] is not None else None)
    tax_base = A + M + O + I
    tax_rate = tax_rate_src if tax_rate_src is not None else D(9)
    tax_computed = (tax_base_src is not None and tax_rate_src is not None
                    and tax_base_src == money(tax_base)
                    and abs(tax_base_src * tax_rate_src / 100 - K) <= D("0.01"))
    total = A + M + O + I + K          # 下浮前（税基×1.09）
    # ---- 下浮/让利系数（2026-11-10 更正）：1.03005 = 1.09 × 0.945 ----
    # 判据走 out\\real\\下浮率登记.json：有登记 → 按下浮后口径；无登记但表-04 偏低 → DISCOUNT_UNEXPLAINED
    entry = _discount_entry(f, D)
    discount = None
    total_out = total
    flags = []
    if entry is not None:
        factor = _factor(entry, D)
        if factor is not None:
            total_out = money(total * factor)
            disc_amt = money(total - total_out)
            diff_after = (source_total - total_out) if source_total is not None else None
            explained = diff_after is not None and abs(diff_after) <= D("0.02")
            discount = {
                "判定": "下浮后金额（系数 %s）" % entry.get("factor"),
                "系数": str(entry.get("factor")),
                "下浮率": entry.get("factor_pct"),
                "下浮前总造价": str(money(total)),
                "下浮额": str(disc_amt),
                "下浮后总造价": str(total_out),
                "源表差_下浮后": str(diff_after) if diff_after is not None else None,
                "登记id": entry.get("id"),
                "依据状态": ("合同/招标依据未取得 → 待核实"
                         if entry.get("open_question") or "未取得" in str(entry.get("status", ""))
                         else "已登记"),
                "已解释": bool(explained),
            }
            if not explained and factor == D("0.945") and source_total is None:
                discount["判定"] = "下浮后金额（系数 %s）；表-04 总造价缺失" % entry.get("factor")
            flags.append("DISCOUNT_APPLIED(%s)" % entry.get("factor"))
            if entry.get("open_question"):
                flags.append("DISCOUNT_BASIS_UNVERIFIED")
            if not explained:
                flags.append("DISCOUNT_MISMATCH")
    else:
        # 无登记：表-04 比下浮前少（且不是 0 差）→ 疑似未登记下浮，不得定性为计算错误
        if source_total is not None and abs(source_total - total) > D("0.02") and source_total < total:
            flags.append("DISCOUNT_UNEXPLAINED")
        discount = {"判定": "无下浮登记", "系数": None, "下浮前总造价": str(money(total)),
                    "下浮后总造价": None, "下浮额": None,
                    "源表差_下浮后": str(source_total - total) if source_total is not None else None,
                    "依据状态": "未登记", "已解释": False}
    return {"A": A, "M": M, "O": O, "I": I, "K": K,
            "total": total_out, "下浮前总造价": total,
            "下浮": discount, "下浮flags": flags, "project": f.get("project", {}),
            "source_total": source_total,
            "tax_base": tax_base, "tax_rate": tax_rate,
            "tax_base_src": tax_base_src, "tax_rate_src": tax_rate_src,
            "tax_computed": tax_computed,
            "汇总行": {"分部分项": a_lbl, "措施": m_lbl, "其他项目": o_lbl,
                    "规费": i_lbl, "税金": k_lbl, "工程总造价": t_lbl},
            "明细差异": notes, "src_state": src, "lack": lack}


def _discount_entry(f, D):
    try:
        import discount_registry
    except Exception:
        return None
    p = f.get("project") or {}
    return discount_registry.lookup(road=p.get("road"), name=p.get("name"), dir_name="")


def _factor(entry, D):
    try:
        return D(str(entry.get("factor")))
    except Exception:
        return None
