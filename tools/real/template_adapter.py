# -*- coding: utf-8 -*-
"""审核书模板适配器：把不同导出模板的一~七汇总读成同一结构。

支持的模板（实测样本 `samples\\白改黑` 30 本）：

  t04  「结算审核」版 —— 工作表 `表-04/08/11/12/13`
        一~七 各一行、单值（只有审定值）；表-13 带税金基数与费率。
  fei1 「审核书」版 —— 工作表 `【费1】单位工程审核对比表`
        一~七 各一行、送审／审定／增减 三值；「计算表达式」列写出算式（含费率与下浮系数）。
  summary 汇总级 —— `【单项1】`/`【项1】`/`表-03`/`表-02+09`，不含单位工程明细。
  unknown 其它。

设计约束（本组纪律）：
  * 本模块只负责「读成同一结构」，不做定性，不改金额；
  * 模板识别基于「表名特征 + 列结构指纹」，不写死单一模板；
  * 读不到的项返回 None，由调用方判缺源，绝不填 0。
"""
import json
import os
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

Q = Decimal("0.01")

KEYS = ("一", "二", "三", "四", "五", "六", "七")
NAMES = {
    "一": "分部分项工程量清单计价合计",
    "二": "单价措施项目清单计价合计",
    "三": "总价措施项目清单计价合计",
    "四": "其他项目清单计价合计",
    "五": "规费",
    "六": "税金",
    "七": "工程总造价",
}
# 可为空且视为合法 0 的项（表内行在、金额空）
ZERO_OK = ("二", "四")

REGISTRY_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "out", "real", "下浮率登记.json")

_SUMMARY_HINTS = ("单项1", "项1", "表-03", "表-02", "表-09", "汇总")


def num(v):
    """单元格 → Decimal（去千分位/全角空格/破折号）。失败返回 None，绝不返回 0。"""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float, Decimal)):
        try:
            return Decimal(str(v)).quantize(Q, rounding=ROUND_HALF_UP)
        except (InvalidOperation, ValueError):
            return None
    s = str(v).replace(",", "").replace("，", "").replace(" ", "").replace("\u3000", "").strip()
    s = s.replace("－", "-").replace("—", "-").replace("￥", "").replace("¥", "").replace("元", "")
    if not s or s in ("-", "/"):
        return None
    try:
        return Decimal(s).quantize(Q, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return None


def q(x):
    return x.quantize(Q, rounding=ROUND_HALF_UP)


def _sheet(wb, kw):
    for sn in wb.sheetnames:
        if kw in sn:
            return wb[sn]
    return None


def detect(wb):
    """返回 (模板码, 说明)。"""
    names = list(wb.sheetnames)
    has = lambda kw: any(kw in n for n in names)  # noqa: E731
    if has("表-04"):
        return "t04", "结算审核版（表-04/08/11/12/13）"
    if has("费1"):
        return "fei1", "审核书版（【费1】单位工程审核对比表）"
    for hint in _SUMMARY_HINTS:
        if has(hint):
            return "summary", "汇总级（%s），非单位工程审核书" % hint
    return "unknown", "无法识别的模板：%s" % names


# ---------------------------------------------------------------- t04

def read_t04(ws):
    """表-04 → ({key: 金额}, {key: 是否出现})。"""
    got, present = {}, {}
    for row in ws.iter_rows(values_only=True):
        cells = ["" if v is None else str(v).strip() for v in row]
        label = cells[1] if len(cells) > 1 else ""
        for key, pat in NAMES.items():
            if label == pat and key not in present:
                present[key] = True
                amt = None
                for c in row[2:8]:
                    v = num(c)
                    if v is not None:
                        amt = v
                        break
                got[key] = amt
    return got, present


def read_t13(ws):
    """表-13 → (规费项, 规费合计, 税金{基数,费率,金额})。"""
    fee_items, fee_total, tax = [], None, {}
    for row in ws.iter_rows(values_only=True):
        cells = ["" if v is None else str(v).strip() for v in row]
        if len(cells) < 8:
            continue
        seq, name = cells[0], cells[1]
        amt = num(row[7])
        base_txt = cells[2] if len(cells) > 2 else ""
        base_val = num(row[4]) if len(row) > 4 else None
        rate_val = num(row[6]) if len(row) > 6 else None
        if name == "规费":
            fee_total = amt
            continue
        if name == "税金":
            tax = {"基数": base_val, "费率": rate_val, "金额": amt, "计算基础": base_txt}
            continue
        if re.fullmatch(r"1(\.\d+)+", seq or "") and amt is not None:
            fee_items.append({"序号": seq, "名称": name, "金额": amt,
                              "计算基础": base_txt, "基数": base_val, "费率": rate_val})
    return fee_items, fee_total, tax


def read_t11(ws):
    """表-11 → (顶层项, 合计, 金额列索引)。"""
    items, total = [], None
    for row in ws.iter_rows(values_only=True):
        cells = ["" if v is None else str(v).strip() for v in row]
        if len(cells) < 7:
            continue
        seq, name = cells[0], cells[2]
        amt = num(row[6]) if len(row) > 6 else None
        if name and "合计" in name:
            if amt is not None and total is None:
                total = amt
            continue
        if re.fullmatch(r"\d+", seq or "") and name:
            items.append({"序号": seq, "名称": name, "金额": amt,
                          "基数": cells[3] if len(cells) > 3 else "",
                          "费率": num(row[5]) if len(row) > 5 else None})
    return items, total


# ---------------------------------------------------------------- fei1

_PCT = re.compile(r"\*\s*([0-9]*\.?[0-9]+)\s*%")


def read_fei1(ws):
    """【费1】 → (sums, present, fee_rows)。

    sums[key] = {"送审": Decimal|None, "审定": Decimal|None,
                 "增减": Decimal|None, "送审表达式": str, "审定表达式": str}
    列位实测：0 序号 1 项目名称 2 送审表达式 3 (空) 4 送审金额
              5 审定表达式 6 (空) 7 审定金额 8 增减金额
    分页重复表头（每页「序号/项目名称/计算表达式」）按「cells[0] 不在一~七」自然跳过。
    """
    sums, present, fee_rows = {}, {}, []
    for row in ws.iter_rows(values_only=True):
        cells = ["" if v is None else str(v).strip() for v in row]
        if len(cells) < 8:
            continue
        seq = cells[0]
        if seq in NAMES and seq not in present:
            present[seq] = True
            sums[seq] = {
                "名称": cells[1],
                "送审表达式": cells[2],
                "送审": num(row[4]) if len(row) > 4 else None,
                "审定表达式": cells[5] if len(cells) > 5 else "",
                "审定": num(row[7]) if len(row) > 7 else None,
                "增减": num(row[8]) if len(row) > 8 else None,
            }
            continue
        if re.fullmatch(r"5(\.\d+)+", seq or "") and cells[1]:
            fee_rows.append({
                "序号": seq, "名称": cells[1],
                "送审表达式": cells[2],
                "送审": num(row[4]) if len(row) > 4 else None,
                "审定表达式": cells[5] if len(cells) > 5 else "",
                "审定": num(row[7]) if len(row) > 7 else None,
            })
    return sums, present, fee_rows


def expr_has_rate(expr):
    """表达式里是否含非 100% 的费率（100% 只是转承，不算费率依据）。"""
    for m in _PCT.finditer(expr or ""):
        try:
            if Decimal(m.group(1)) != Decimal(100):
                return True
        except InvalidOperation:
            continue
    return False


def expr_rate(expr):
    """取表达式里第一个非 100% 费率（百分数）。"""
    for m in _PCT.finditer(expr or ""):
        try:
            v = Decimal(m.group(1))
        except InvalidOperation:
            continue
        if v != Decimal(100):
            return v
    return None


def fei1_lump_sum_items(ws):
    """【费1】里「三 总价措施」下的顶层项（纯整数序号的 5、6…）。"""
    items = []
    for row in ws.iter_rows(values_only=True):
        cells = ["" if v is None else str(v).strip() for v in row]
        if len(cells) < 8:
            continue
        seq, name = cells[0], cells[1]
        if re.fullmatch(r"\d+", seq or "") and name:
            items.append({"序号": seq, "名称": name,
                          "金额": num(row[7]) if len(row) > 7 else None,
                          "表达式": cells[5] if len(cells) > 5 else ""})
    return items


# ---------------------------------------------------------------- 下浮率登记

def load_discount_registry(path=None):
    p = path or REGISTRY_PATH
    if not os.path.isfile(p):
        return {"factors": [], "by_factor": {}, "path": p, "exists": False}
    with open(p, encoding="utf-8") as f:
        d = json.load(f)
    by_factor = {}
    for e in d.get("entries", []):
        try:
            by_factor[Decimal(str(e["factor"]))] = e
        except (InvalidOperation, KeyError):
            continue
    return {"factors": sorted(by_factor), "by_factor": by_factor,
            "path": p, "exists": True, "rules": d.get("rules", {})}


def judge_discount(base, rate_pct, total, registry):
    """判 总造价 是否可由「(1+税率)×登记下浮系数」解释。

    返回 dict(status, factor, expected, diff, basis_verified, note)
      status:
        NO_DISCOUNT          未下浮，E == 税基×(1+税率)
        DISCOUNT_APPLIED     命中登记系数（依据状态另给）
        DISCOUNT_UNEXPLAINED 既非原价，也不匹配任何登记系数 → 才是真异常
        INSUFFICIENT         要素不全，不出结论
    """
    if base is None or total is None or rate_pct is None:
        return {"status": "INSUFFICIENT", "factor": None, "expected": None,
                "diff": None, "basis_verified": None,
                "note": "缺税基／税率／总造价，不出结论"}
    k = Decimal(1) + Decimal(rate_pct) / Decimal(100)
    plain = q(base * k)
    diff_plain = (total - plain)
    if abs(diff_plain) <= Decimal("0.02"):
        return {"status": "NO_DISCOUNT", "factor": Decimal(1), "expected": plain,
                "diff": diff_plain, "basis_verified": True, "note": "未下浮，表列=税基×(1+税率)"}

    for f in registry.get("factors", []):
        exp = q(base * k * f)
        d = total - exp
        if abs(d) <= Decimal("0.02"):
            e = registry["by_factor"][f]
            basis_ok = False  # 登记表的 open_question 一律要求合同依据
            return {"status": "DISCOUNT_APPLIED", "factor": f, "expected": exp, "diff": d,
                    "basis_verified": basis_ok,
                    "note": "命中登记下浮系数 %s（下浮 %s）；依据状态：待核实（%s）"
                            % (f, e.get("factor_pct", "?"), e.get("status", "?"))}

    implied = (total / base / k) if base else None
    return {"status": "DISCOUNT_UNEXPLAINED", "factor": None, "expected": plain,
            "diff": diff_plain, "basis_verified": None,
            "note": "既非原价，也不匹配任何登记系数；隐含系数 %s，需人工核实"
                    % (("%.6f" % implied) if implied is not None else "-")}


def is_discount_explained(verdict):
    return verdict["status"] in ("NO_DISCOUNT", "DISCOUNT_APPLIED")
