# -*- coding: utf-8 -*-
"""解析白改黑 13 条路的审核书 xlsx -> out\\real\\<路名>\\*.csv + 合并 CSV。

三类坑按 Chief 实测口径处理：
  1) 清单编码有两类：12 位国标码 + 补充码（专业2位 + B + 3位序号，如 04B001）
  2) 金额/数值列 str/float 混排，需去千分位、去空格、转 Decimal/float
  3) 小计行（本页小计/分部小计[..]/分部分项合计/人工小计…）与分页重复表头必须跳过

输出（每路一个目录）：
  清单明细.csv  措施项目.csv  其他项目.csv  人材机.csv  费用汇总.csv
以及 out\\real\\_all\\*.csv 全量合并件。
"""
import os
import csv
import re
import glob
from decimal import Decimal, InvalidOperation

from openpyxl import load_workbook

ROOT = r"D:\dsh\计价软件"
SRC = os.path.join(ROOT, "samples", "白改黑",
                   "1、高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程（审核书）",
                   "高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程")
OUT = os.path.join(ROOT, "out", "real")

SKIP_NAME = re.compile(r"^(本页小计|分部小计|分部分项合计|分部分项工程量清单计价合计|合计|小计|"
                       r"编制人|审核人|审定人|工程名称|单位工程|措施项目审核|分部分项与可计量)")
SECTION_ROLLUP = re.compile(r"^分部小计\[(.+?)\]$")
SUPP_CODE = re.compile(r"^\d{2}B\d{3,}$")
STD_CODE = re.compile(r"^\d{12}$")


def num(v):
    """str/float 混排归一化：去千分位/空格/％/元，空与非数值 -> None。"""
    if v is None:
        return None
    if isinstance(v, (int, float, Decimal)):
        try:
            return Decimal(str(v))
        except InvalidOperation:
            return None
    s = str(v).strip().replace(",", "").replace("，", "").replace(" ", "").replace("　", "")
    if s in ("", "-", "—", "/", "None"):
        return None
    s = s.replace("％", "%").rstrip("%")
    s = s.replace("元", "").strip()
    # 纯数字（含负号/小数点）
    if re.fullmatch(r"-?\d+(\.\d+)?", s):
        try:
            return Decimal(s)
        except InvalidOperation:
            return None
    return None


def cells(ws, row):
    return [" " if c is None else str(c).strip() for c in row]


def find_sheet(wb, kw):
    for sn in wb.sheetnames:
        if kw in sn:
            return sn
    return None


def parse_fenbu(ws):
    """分部分项：返回 (items, subtotals, pending)。kind 区分分部分项/单价措施（可计量措施段）。"""
    items, subtotals = [], []
    cur, pending = [], []
    header_seen = False
    in_measure = False
    for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
        c = cells(ws, row)
        a, b, name, d, unit = c[0], c[1], c[2], c[3], c[4]
        if "项目编码" in " ".join(c[:4]):
            header_seen = True
            continue
        if not header_seen:
            continue
        if not any(c):
            continue
        if name.startswith("编制人") or "工程名称" in a:
            continue
        if not b.strip() and name and not name.startswith(("本页小计", "合计")):
            nn = name.replace(" ", "")
            if "可计量措施" in nn or "单价措施" in nn:
                in_measure = True
            if nn.startswith("分部分项清单小计"):
                in_measure = False
            pending.append(name)
            continue
        m = SECTION_ROLLUP.match(name.replace(" ", ""))
        if m:
            sec = m.group(1)
            for it in cur:
                it["section"] = sec
            subtotals.append({"section": sec, "row": ri,
                              "amount_submit": num(c[7]), "amount_audit": num(c[11]),
                              "delta": num(c[12])})
            cur = []
            continue
        # 一级标题「分部分项清单」/纯分部名：A、B 空且 C 非空且无单位无金额
        if not a and not b and name and num(c[5]) is None and num(c[11]) is None:
            pending.append(name)
            continue
        if SKIP_NAME.match(name):
            continue
        code = b.replace(" ", "")
        if not (STD_CODE.match(code) or SUPP_CODE.match(code)):
            continue
        items.append({
            "seq": a, "code": code, "name": name, "unit": unit,
            "qty_submit": num(c[5]), "price_submit": num(c[6]), "amount_submit": num(c[7]),
            "qty_audit": num(c[8]), "price_audit": num(c[10]), "amount_audit": num(c[11]),
            "delta": num(c[12]), "note": c[14],
            "section": "", "feature": "", "page": ri,
            "kind": "单价措施" if in_measure else "分部分项",
        })
        cur.append(items[-1])
    # 拆分 名称与特征
    for it in items:
        txt = it["name"]
        lines = [l.strip() for l in txt.split("\n") if l.strip()]
        if len(lines) > 1:
            it["name"] = lines[0]
            it["feature"] = "\n".join(lines[1:])
    return items, subtotals, pending


def parse_cuoshi(ws):
    items, group = [], []
    header_seen = False
    for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
        c = cells(ws, row)
        a, name, unit = c[0], c[1], c[2]
        if "项目名称" in c[1] or "项目名称" in c[2]:
            header_seen = True
            continue
        if not header_seen or not any(c):
            continue
        if name.startswith("编制人") or "工程名称" in a:
            continue
        if not a and name and num(c[6]) is not None:
            group.append(name)          # 「市政建筑工程总价措施项目」等分组
            continue
        if not a and name and num(c[6]) is None and num(c[10]) is None:
            group.append(name)
            continue
        if not a:
            continue
        items.append({
            "seq": a, "name": name, "unit": unit,
            "base_submit": c[3], "rate_submit": num(c[5]), "amount_submit": num(c[6]),
            "base_audit": c[7], "rate_audit": num(c[9]), "amount_audit": num(c[10]),
            "delta": num(c[11]), "note": c[12] if len(c) > 12 else "",
            "group": group[-1] if group else "", "page": ri,
        })
    return items


def parse_qita(ws):
    items = []
    header_seen = False
    for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
        c = cells(ws, row)
        a, name = c[0], c[1]
        if "项目名称" in name:
            header_seen = True
            continue
        if not header_seen or not any(c) or name.startswith("编制人"):
            continue
        if not a:
            continue
        items.append({"seq": a, "name": name,
                      "amount_submit": num(c[2]), "amount_audit": num(c[4]),
                      "delta": num(c[5]), "note": c[7] if len(c) > 7 else ""})
    return items


def parse_rencaiji(ws):
    items, cat = [], ""
    header_seen = False
    for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
        c = cells(ws, row)
        a, code, name, spec, unit = c[0], c[1], c[2], c[3], c[4]
        if "材料编码" in " ".join(c[:4]):
            header_seen = True
            continue
        if not header_seen or not any(c):
            continue
        if name.startswith("编制人") or "工程名称" in a:
            continue
        key = name.replace(" ", "")
        if key in ("人工", "材料", "机械", "主材", "设备"):
            cat = key
            continue
        if key.endswith("小计") or key.endswith("合计"):
            continue
        if not a:
            continue
        items.append({
            "seq": a, "category": cat, "code": code.replace(" ", ""), "name": name,
            "spec": spec, "unit": unit, "budget_price": num(c[5]),
            "qty_submit": num(c[7]), "market_submit": num(c[8]), "amount_submit": num(c[9]),
            "qty_audit": num(c[10]), "market_audit": num(c[12]), "amount_audit": num(c[13]),
            "delta_price": num(c[14]), "delta_amount": num(c[15]),
            "note": c[16] if len(c) > 16 else "", "page": ri,
        })
    return items


def parse_fee(ws):
    items = []
    header_seen = False
    for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
        c = cells(ws, row)
        a, name = c[0], c[1]
        if "项目名称" in name:
            header_seen = True
            continue
        if not header_seen or not any(c) or name.startswith("编制人"):
            continue
        if not a:
            continue
        items.append({
            "seq": a, "name": name,
            "expr_submit": c[2], "amount_submit": num(c[4]),
            "expr_audit": c[5], "amount_audit": num(c[7]),
            "delta": num(c[8]), "note": c[9] if len(c) > 9 else "", "page": ri,
        })
    return items


def write_csv(path, cols, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            w.writerow(["" if r.get(k) is None else r.get(k) for k in cols])


def main():
    os.makedirs(OUT, exist_ok=True)
    roads = sorted([d for d in os.listdir(SRC) if os.path.isdir(os.path.join(SRC, d))])
    print("路数:", len(roads), roads)
    allb, allm, allo, allr, allf = [], [], [], [], []
    summary = []
    for road in roads:
        xp = os.path.join(SRC, road, road + ".xlsx")
        if not os.path.exists(xp):
            cand = glob.glob(os.path.join(SRC, road, "*.xlsx"))
            if not cand:
                print("  !! 缺 xlsx:", road)
                continue
            xp = cand[0]
        wb = load_workbook(xp, data_only=True)
        sn_b = find_sheet(wb, "分部")
        sn_m = find_sheet(wb, "措施")
        sn_o = find_sheet(wb, "其他")
        sn_r = find_sheet(wb, "人材机")
        sn_f = find_sheet(wb, "费")
        boq, subtot, pend = parse_fenbu(wb[sn_b]) if sn_b else ([], [], [])
        mea = parse_cuoshi(wb[sn_m]) if sn_m else []
        oth = parse_qita(wb[sn_o]) if sn_o else []
        res = parse_rencaiji(wb[sn_r]) if sn_r else []
        fee = parse_fee(wb[sn_f]) if sn_f else []
        d = os.path.join(OUT, road)
        os.makedirs(d, exist_ok=True)
        write_csv(os.path.join(d, "清单明细.csv"),
                  ["seq", "code", "name", "feature", "unit", "qty_submit", "price_submit",
                   "amount_submit", "qty_audit", "price_audit", "amount_audit", "delta",
                   "section", "note", "page"], boq)
        write_csv(os.path.join(d, "措施项目.csv"),
                  ["seq", "name", "unit", "base_submit", "rate_submit", "amount_submit",
                   "base_audit", "rate_audit", "amount_audit", "delta", "note", "group", "page"], mea)
        write_csv(os.path.join(d, "其他项目.csv"),
                  ["seq", "name", "amount_submit", "amount_audit", "delta", "note"], oth)
        write_csv(os.path.join(d, "人材机.csv"),
                  ["seq", "category", "code", "name", "spec", "unit", "budget_price",
                   "qty_submit", "market_submit", "amount_submit", "qty_audit", "market_audit",
                   "amount_audit", "delta_price", "delta_amount", "note", "page"], res)
        write_csv(os.path.join(d, "费用汇总.csv"),
                  ["seq", "name", "expr_submit", "amount_submit", "expr_audit", "amount_audit",
                   "delta", "note", "page"], fee)
        # 汇总
        sum_audit = sum((x["amount_audit"] or Decimal(0)) for x in boq)
        sum_submit = sum((x["amount_submit"] or Decimal(0)) for x in boq)
        sup = [x["code"] for x in boq if SUPP_CODE.match(x["code"])]
        fee_boq = next((f["amount_audit"] for f in fee if "分部分项" in f["name"]
                        and "合计" in f["name"]), None)
        summary.append({
            "road": road, "n_boq": len(boq), "n_supp": len(sup),
            "boq_audit_sum": sum_audit, "boq_submit_sum": sum_submit,
            "fee_boq_audit": fee_boq,
            "diff_boq": (sum_audit - fee_boq) if fee_boq is not None else None,
            "n_measure": len(mea), "n_other": len(oth), "n_resource": len(res),
            "n_fee": len(fee), "n_subtot": len(subtot),
        })
        for x in boq:
            x["road"] = road
        for x in mea:
            x["road"] = road
        for x in oth:
            x["road"] = road
        for x in res:
            x["road"] = road
        for x in fee:
            x["road"] = road
        allb += boq; allm += mea; allo += oth; allr += res; allf += fee
        print("  %-8s 清单%3d(补充%d) 措施%3d 其他%2d 人材机%3d 费%2d | 审定合计=%s 费表=%s 差=%s"
              % (road, len(boq), len(sup), len(mea), len(oth), len(res), len(fee),
                 sum_audit, fee_boq,
                 (sum_audit - fee_boq) if fee_boq is not None else "-"))

    ad = os.path.join(OUT, "_all")
    os.makedirs(ad, exist_ok=True)
    write_csv(os.path.join(ad, "清单明细_全路.csv"),
              ["road", "seq", "code", "name", "feature", "unit", "qty_submit", "price_submit",
               "amount_submit", "qty_audit", "price_audit", "amount_audit", "delta",
               "section", "note", "page"], allb)
    write_csv(os.path.join(ad, "措施项目_全路.csv"),
              ["road", "seq", "name", "unit", "base_submit", "rate_submit", "amount_submit",
               "base_audit", "rate_audit", "amount_audit", "delta", "note", "group", "page"], allm)
    write_csv(os.path.join(ad, "其他项目_全路.csv"),
              ["road", "seq", "name", "amount_submit", "amount_audit", "delta", "note"], allo)
    write_csv(os.path.join(ad, "人材机_全路.csv"),
              ["road", "seq", "category", "code", "name", "spec", "unit", "budget_price",
               "qty_submit", "market_submit", "amount_submit", "qty_audit", "market_audit",
               "amount_audit", "delta_price", "delta_amount", "note", "page"], allr)
    write_csv(os.path.join(ad, "费用汇总_全路.csv"),
              ["road", "seq", "name", "expr_submit", "amount_submit", "expr_audit",
               "amount_audit", "delta", "note", "page"], allf)
    write_csv(os.path.join(ad, "路级汇总.csv"),
              ["road", "n_boq", "n_supp", "boq_audit_sum", "boq_submit_sum", "fee_boq_audit",
               "diff_boq", "n_measure", "n_other", "n_resource", "n_fee", "n_subtot"], summary)
    print("")
    print("合并件 ->", ad)
    print("路级汇总行数:", len(summary))
    bad = [s for s in summary if s["diff_boq"] not in (None, Decimal(0))]
    print("分部分项合计与费表不一致的路:", len(bad))
    for s in bad:
        print("   ", s["road"], s["boq_audit_sum"], s["fee_boq_audit"], s["diff_boq"])


if __name__ == "__main__":
    main()
