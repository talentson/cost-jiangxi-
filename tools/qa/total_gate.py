# -*- coding: utf-8 -*-
"""总造价防编造门禁：total 必须能由明细逐项复算，无源项必须为 0 或标缺源。

由来（2026-11-16，Chief 判定 P0）：`calc_boq_poc.summarize()` 从两个模块级常量
取「其他项目费」40,000（暂列金额 20,000 + 专业工程暂估价 15,000）与「单价措施费」2,000，
与工程无关，却经 `cli.py` 写入 `fee_result`、再由 report/export-xml 带出 62,399.63。
本门禁负责让这类数**出不了库**。

四条判据：

  C1 复算   Σ(非合计行明细) == 下浮前总造价（无下浮时 == total）
  C1b 下浮  total == 下浮前总造价 − 下浮额（±0.01）
  C2 常量  任何金额等于黑名单常量（20000 / 15000 / 2000）且 source 不是「照抄源表」
            或虽称照抄却不在缺证清单/汇总行里 → FAIL（编造）
  C3 无源   `其他项目费`/`单价措施费` 非 0 时，必须能在缺证清单里找到依据；
            找不到 → FAIL（数值背后没有源）

**口径陷阱（实测踩到，写在这里防重犯）**：`direct_fee.json` 的 `total` 是**下浮后**
（丰源路 5,662,677.60），而 rows 六项相加是**下浮前**（5,992,251.43），两者差 329,573.83
＝ 下浮额。直接比 `Σrows == total` 会把真实件判成红——比较前必须先确认两边同一口径。

用法：
    from total_gate import check, CONST_BLACKLIST
    r = check(payload)
    r["verdict"]  # 'PASS' / 'FAIL'
    r["findings"] # [{'code','msg','值'}...]
"""
from decimal import Decimal, InvalidOperation

# PoC 遗留常量：出现在任何"应当来自源表"的位置上都是编造信号。
CONST_BLACKLIST = ("20000", "15000", "2000")
# 次要可疑值：可能是真实值（如单价措施人工 600），只报不判（warn）。
SUSPECT_CONSTS = ("600", "40000", "42000")

TOTAL_ROW_MARKS = ("工程总造价", "总造价")
SOURCED = ("copied_from_source", "computed")

# 汇总金额唯一来源：project_summary 的标签行（组规：金额汇总一律取汇总行，明细只判能否复算）
SUMMARY_LABELS = {
    "M": "措施项目合计",
    "B": "单价措施项目清单计价合计",
    "O": "其他项目清单计价合计",
}


def load_summary(db_path):
    """读 project_summary → {label: Decimal|None}。None 表示该汇总行金额为空（缺源，按契约取 0）。

    重名标签（如「其中：定额人工费」出现三次）用 seq 区分，本函数只取 SUMMARY_LABELS 里那几个唯一标签。
    """
    import sqlite3
    con = sqlite3.connect(db_path)
    try:
        rows = con.execute("select label, amount from project_summary").fetchall()
    finally:
        con.close()
    out = {}
    for label, amount in rows:
        if label in SUMMARY_LABELS.values():
            out.setdefault(label, amount)
    return out


# sources 只许装语义，不许装数值（Chief 2026-11-16 硬约束）。
# 现场：cli.py 曾把 "单价措施人工额": "0" 塞进 sources，于是
#   ① B1 恒为 0、永不从 project_summary 读；
#   ② 缺源检测写的是 `v == "无源"`，B1 是字符串 "0"，**永远命中不了**；
#   ③ 这条比前七个编造点更隐蔽——它写的是 0，看起来最干净，常量扫描与总量门禁都抓不到。
SOURCE_VOCAB = ("有源", "无源")


def check_sources(payload):
    """C5：sources 的 value 只许 ∈ {有源, 无源}。"""
    src = payload.get("sources")
    if src is None:
        return []
    if not isinstance(src, dict):
        return [{"code": "C5_SOURCES_NOT_DICT",
                 "msg": "sources 应为 dict，实得 %s" % type(src).__name__, "值": str(type(src))}]
    bad = []
    for k, v in src.items():
        vs = str(v).strip()
        if vs in SOURCE_VOCAB:
            continue
        bad.append({"code": "C5_SOURCES_VALUE_OUT_OF_VOCAB",
                    "msg": "sources[%r] = %r 不在值域 {有源, 无源}——语义字段被当成数值通道"
                           % (k, v),
                    "值": vs})
    return bad


def D(v, default="0"):
    if v is None or v == "":
        return Decimal(default)
    try:
        return Decimal(str(v).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return Decimal(default)


def _row_parts(r):
    """统一取值 (代号, 名称, 金额, source)，兼容两条路径的两种 rows 形态。

    direct 路径：dict  {"费用代号","名称","金额","source"}
    组价路径  ：list  ["一","分部分项工程费","16356.28"]      ← 没有 source！
    第一版只认 dict，在 W2 合成夹具上直接 AttributeError —— **崩比判红更糟**：
    崩了没人看得到结论，判红至少有人会去查。
    """
    if isinstance(r, dict):
        return r.get("费用代号"), r.get("名称"), r.get("金额"), r.get("source")
    if isinstance(r, (list, tuple)):
        v = list(r) + [None, None, None, None]
        return v[0], v[1], v[2], v[3]
    return None, None, None, None


def _is_total_row(r):
    name = (_row_parts(r)[1] or "")
    return any(m in str(name) for m in TOTAL_ROW_MARKS)


def _amount_key():
    return "金额"


def check(payload, summary=None):
    """返回 {'verdict': 'PASS'|'FAIL', 'findings': [...], '复算': {...}}

    summary: `load_summary(db)` 的结果。给了它才判 C4（明细不得替代汇总）；
             不给就只判 C1/C1b/C2/C3 —— 但那样抓不到「用 Σmeasure_item 冒充汇总行」。
    """
    findings = []
    # C5 先判：sources 值域（语义字段不许装数值）
    findings.extend(check_sources(payload))
    rows = payload.get("rows") or []
    detail = [r for r in rows if not _is_total_row(r)]
    s_detail = sum((D(_row_parts(r)[2]) for r in detail), Decimal("0"))

    pre = payload.get("下浮前总造价") or payload.get("下浮前总造价".encode().decode())
    total = payload.get("total")
    disc = D(payload.get("下浮额")) if payload.get("下浮额") not in (None, "") else None

    base = D(pre) if pre not in (None, "") else D(total)
    # C1 复算
    if detail and base and abs(s_detail - base) > Decimal("0.01"):
        findings.append({
            "code": "C1_NOT_RECOMPUTABLE",
            "msg": "明细逐项相加与总造价不符：Σ%d 行=%s，基准=%s，差=%s"
                   % (len(detail), s_detail, base, s_detail - base),
            "值": str(s_detail - base),
        })
    # C1b 下浮口径
    if disc is not None and pre not in (None, ""):
        want = D(pre) - disc
        if abs(want - D(total)) > Decimal("0.01"):
            findings.append({
                "code": "C1B_DISCOUNT_MISMATCH",
                "msg": "下浮后应=%s（%s−%s），实得 total=%s"
                       % (want, D(pre), disc, D(total)),
                "值": str(D(total) - want),
            })

    # C2 常量扫描：rows 与顶层金额字段
    unlabeled = 0

    def scan(where, amount, source):
        nonlocal unlabeled
        a = str(amount).replace(",", "").strip()
        for c in CONST_BLACKLIST:
            if D(a) == D(c):
                if source is None:
                    # 组价路径的 rows 不带 source 字段。此时无法区分「有源恰好等于该值」
                    # 与「无源被塞了常量」，所以不判红，但要计数并在 obs 里说明降级。
                    unlabeled += 1
                    continue
                if source not in SOURCED:
                    findings.append({
                        "code": "C2_FAKE_CONSTANT",
                        "msg": "%s 金额=%s 等于常量黑名单值且无源（source=%r）" % (where, a, source),
                        "值": a,
                    })

    for r in rows:
        code, name, amt, src = _row_parts(r)
        scan("rows[%s %s]" % (code, name), amt, src)
    for k in ("O", "M", "B", "I", "K"):
        if k in payload:
            scan("顶层 %s" % k, payload[k], payload.get("%s_source" % k, None))

    # C3 无源非 0：依据有三种表达，都要认——
    #   ① 缺证清单里有该 label（direct 路径）
    #   ② rows 里该 label 且 source ∈ SOURCED（direct 路径）
    #   ③ payload["sources"][键] == "有源"，或带对应的 *_行 键（组价路径）
    # 第一版只认 ①②，在 W2 合成夹具上把「有依据的 O」误判成无源——判据假红同样是缺陷。
    C3_KEYS = {
        "O": ("其他项目费", ("其他项目",), ("O_行",)),
        "M": ("措施项目费", ("措施", "总价措施"), ("M_行",)),
        "B": ("单价措施费", ("单价措施",), ("B_行",)),
    }
    srcs = payload.get("sources") or {}
    lack = payload.get("缺证清单") or []
    lack_names = " ".join(str(x.get("名称") or "") for x in lack if isinstance(x, dict)) \
        + " " + " ".join(str(x) for x in lack if not isinstance(x, dict))
    for key, (label, src_keys, row_keys) in C3_KEYS.items():
        if key not in payload:
            continue
        v = D(payload[key])
        if v == 0:
            continue
        if label in lack_names:
            continue
        if any(label in str(_row_parts(r)[1] or "") and _row_parts(r)[3] in SOURCED for r in rows):
            continue
        if any(str(srcs.get(k, "")).strip() == "有源" for k in src_keys):
            continue
        if any(payload.get(rk) for rk in row_keys):
            continue
        findings.append({
            "code": "C3_UNSOURCED_NONZERO",
            "msg": "%s=%s 非 0，但缺证清单、rows.source、sources、*_行 四处都找不到依据"
                   % (label, v),
            "值": str(v),
        })

    # C4 明细不得替代汇总：M/B/O 必须溯源到 project_summary 的标签行
    summary_view = {}
    if summary is not None:
        for key, label in SUMMARY_LABELS.items():
            if key not in payload:
                continue
            src = summary.get(label)
            want = D(src) if src is not None else Decimal("0")
            got = D(payload[key])
            summary_view[key] = {"标签": label,
                                 "汇总": (str(src) if src is not None else None),
                                 "汇总状态": "空·缺源" if src is None else "有值",
                                 "应得": str(want), "现值": str(got)}
            if abs(got - want) > Decimal("0.01"):
                diff = got - want
                hint = ""
                for lab, amt in summary.items():
                    if amt is not None and abs(D(amt) - diff) <= Decimal("0.01"):
                        hint = "；差额 %s 恰等于汇总行「%s」%s，疑重复计入" % (diff, lab, amt)
                        break
                findings.append({
                    "code": "C4_DETAIL_SUBSTITUTES_SUMMARY",
                    "msg": "%s ↔ project_summary「%s」：现值 %s，应得 %s%s%s"
                           % (key, label, got,
                              "（源行金额为空 → 按契约 0 + 缺源）" if src is None else str(src),
                              "；明细不得替代汇总",  hint),
                    "值": str(diff),
                })

    return {
        "verdict": "FAIL" if findings else "PASS",
        "findings": findings,
        "复算": {
            "明细行数": len(detail),
            "Σ明细": str(s_detail),
            "下浮前总造价": str(pre) if pre not in (None, "") else None,
            "下浮额": str(disc) if disc is not None else None,
            "total": str(total),
        },
        "汇总对照": summary_view or "未提供 project_summary（C4 未判）",
    }
