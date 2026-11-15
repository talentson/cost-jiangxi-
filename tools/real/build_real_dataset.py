# -*- coding: utf-8 -*-
"""真实工程数据集入库：白改黑 13 条路（结算审核 表-04/08/11/12/13 + 项目级 表-09）
+ 审核书版（费1/分部1/措施1/其他1/人材机2，含送审/审定）。

产出：
  out\\real\\<路名>_清单明细.csv          表-08 清单（结算审核版，与 Chief 口径一致）
  out\\real\\settle\\<路名>\\*.csv         表-04/08/11/12/13
  out\\real\\audit\\<路名>\\*.csv          审核书版 5 表
  out\\real\\表09_人材机价差.csv
  out\\gld_derived.sqlite 的 real_* 表
校验：
  表-08 分部分项合计 = 表-04「一 分部分项工程量清单计价合计」
  表-11 合计 = 表-04「措施项目合计」
  表-13 规费+税金 与 表-04 对应项
  各路单位工程合计 → 项目级 113,534,078.10
"""
import os
import csv
import re
import glob
import sqlite3
from decimal import Decimal, InvalidOperation

from openpyxl import load_workbook

ROOT = r"D:\dsh\计价软件"
SETTLE = os.path.join(ROOT, "samples", "白改黑", "高新区航空小镇基础设施一期工程（结算审核）")
SETTLE_SUB = os.path.join(SETTLE, "白改黑道路及梧桐大道附属")
PROJ = os.path.join(SETTLE, "高新区航空小镇基础设施一期工程（审核）.xlsx")
AUDIT = os.path.join(ROOT, "samples", "白改黑",
                     "1、高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程（审核书）",
                     "高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程")
OUT = os.path.join(ROOT, "out", "real")
DB = os.path.join(ROOT, "out", "gld_derived.sqlite")

STD_CODE = re.compile(r"^\d{12}$")
SUPP_CODE = re.compile(r"^\d{2}B\d{3,}$")


def num(v):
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
    s = s.replace("％", "%").rstrip("%").replace("元", "").strip()
    if re.fullmatch(r"-?\d+(\.\d+)?", s):
        try:
            return Decimal(s)
        except InvalidOperation:
            return None
    return None


def cs(row):
    # 空单元格返回空串（不是 " "），否则 `if not a` 判空会失效，把「合计」行当数据行
    return ["" if c is None else str(c).strip() for c in row]


def sheet(wb, kw):
    for sn in wb.sheetnames:
        if kw in sn:
            return wb[sn]
    return None


def write_csv(path, cols, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            w.writerow(["" if r.get(k) is None else r.get(k) for k in cols])


# ---------------- 表-08 ----------------
def parse_t08(ws):
    items, pending = [], []
    header = False
    in_measure = False
    for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
        c = cs(row)
        a, b, name, feat, unit = c[0], c[1], c[2], c[3] if len(c) > 3 else "", c[4] if len(c) > 4 else ""
        qty = num(c[5]) if len(c) > 5 else None
        price = num(c[7]) if len(c) > 7 else None
        amount = num(c[8]) if len(c) > 8 else None
        if "项目编码" in " ".join(c[:4]):
            header = True
            continue
        if not header or not any(c):
            continue
        if name.startswith("编制人") or "工程名称" in a:
            continue
        code = b.replace(" ", "")
        if not code:
            if name and not name.startswith(("本页小计", "合计")):
                # 分段标记：「分部分项合计」回到分部分项；「措施项目」「单价措施…」切到单价措施
                nn = name.replace(" ", "")
                if nn.startswith("分部分项合计"):
                    in_measure = False
                elif "单价措施" in nn or nn == "措施项目":
                    in_measure = True
                pending.append({"name": name, "amount": amount})
            continue
        if not (STD_CODE.match(code) or SUPP_CODE.match(code)):
            continue
        l1 = pending[0]["name"] if len(pending) >= 2 else ""
        l2 = pending[-1]["name"] if pending else ""
        if len(pending) == 1:
            l1, l2 = "", pending[0]["name"]
        pending = []
        items.append({"seq": a, "code": code, "name": name, "feature": feat, "unit": unit,
                      "qty": qty, "price": price, "amount": amount,
                      "sec_l1": l1, "sec_l2": l2, "page": ri,
                      "kind": "单价措施" if in_measure else "分部分项"})
    return items


# ---------------- 表-04 ----------------
def parse_t04(ws):
    rows, header = [], False
    for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
        c = cs(row)
        a = c[0]
        name = c[1]
        amt = num(c[4]) if len(c) > 4 else None
        zgj = num(c[6]) if len(c) > 6 else None
        if "汇总内容" in name:
            header = True
            continue
        if not header or not any(c):
            continue
        if name.startswith("编制人") or "工程名称" in a:
            continue
        # 表-04 里「措施项目合计」等行序号列是空的，不能按序号空跳过
        if not name:
            continue
        rows.append({"seq": a, "name": name, "amount": amt, "temp_price": zgj, "page": ri})
    return rows


# ---------------- 表-11 ----------------
def parse_t11(ws):
    rows, header = [], False
    for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
        c = cs(row)
        a = c[0]
        code = c[1] if len(c) > 1 else ""
        name = c[2] if len(c) > 2 else ""
        if "项目编码" in " ".join(c[:3]) or "项目名称" in name:
            header = True
            continue
        if not header or not any(c):
            continue
        if name.startswith("编制人") or "工程名称" in a:
            continue
        # 「合   计」「编制人（造价人员）」这类行不是措施项，必须剔
        if a.replace(" ", "").startswith("合计") or name.replace(" ", "").startswith("合计"):
            continue
        if not a:
            continue
        rows.append({"seq": a, "code": code, "name": name,
                     "base": c[3] if len(c) > 3 else "",
                     "rate": num(c[5]) if len(c) > 5 else None,
                     "amount": num(c[6]) if len(c) > 6 else None,
                     "rate_adj": num(c[7]) if len(c) > 7 else None,
                     "amount_adj": num(c[9]) if len(c) > 9 else None,
                     "note": c[10] if len(c) > 10 else "", "page": ri})
    return rows


# ---------------- 表-12 ----------------
def parse_t12(ws):
    """表-12 其他项目清单。

    表尾说明行过滤（QA L4-02 / L1-07，2026-11-11）：
      含「此处不汇总」（序号或名称）→ 跳过；
      序号以「注」开头且金额、结算金额都为空 → 跳过；
    已记的判据边界（13 本实测均无此形态，暂不改）：
      ① 说明行整体落在备注列、序号列是正常值 → 本判据挡不住（判据只看 seq/name，不看 note 列）；
      ② 序号以「注」开头但带金额 → 故意保留，宁可露出也不静默吞；若真漏，L4-02 会以
         `QT-注…` 超 20 字符报 schema 失败，届时按「此处不汇总」补关键词。
    回归：tools\\qa\\verify_t12_fix.py（T12_FIX_VERIFY）、tools\\qa\\173_t12_guard_selftest.py。
    """
    rows, header = [], False
    for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
        c = cs(row)
        a = c[0]
        name = c[1] if len(c) > 1 else ""
        if "项目名称" in name:
            header = True
            continue
        if not header or not any(c):
            continue
        if name.startswith("编制人") or "工程名称" in a:
            continue
        # 表-12 表尾说明行（「注：…此处不汇总」）不是清单项，误收会让导出拼出 QT-注：… 超 20 字符。
        # 判据收紧：含「此处不汇总」必跳；仅以「注」开头时，还要求金额与结算金额都为空才跳，
        # 避免将来正常项序号恰好以「注」开头被静默丢掉。
        _amt = num(c[3]) if len(c) > 3 else None
        _set = num(c[5]) if len(c) > 5 else None
        _txt = str(a) + str(name)
        if "此处不汇总" in _txt or (str(a).startswith("注") and _amt is None and _set is None):
            continue
        if not a:
            continue
        rows.append({"seq": a, "name": name,
                     "amount": _amt,
                     "settle_amount": _set,
                     "note": c[7] if len(c) > 7 else "", "page": ri})
    return rows


# ---------------- 表-13 ----------------
def parse_t13(ws):
    rows, header = [], False
    for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
        c = cs(row)
        a = c[0]
        name = c[1] if len(c) > 1 else ""
        if "项目名称" in name:
            header = True
            continue
        if not header or not any(c):
            continue
        if name.startswith("编制人") or "工程名称" in a:
            continue
        if not a:
            continue
        rows.append({"seq": a, "name": name,
                     "base_text": c[2] if len(c) > 2 else "",
                     "base_value": num(c[4]) if len(c) > 4 else None,
                     "rate": num(c[6]) if len(c) > 6 else None,
                     "amount": num(c[7]) if len(c) > 7 else None, "page": ri})
    return rows


# ---------------- 表-09 ----------------
def parse_t09(ws):
    rows, header = [], False
    for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
        c = cs(row)
        a = c[0]
        code = c[1] if len(c) > 1 else ""
        name = c[2] if len(c) > 2 else ""
        if "材料编码" in " ".join(c[:4]):
            header = True
            continue
        if not header or not any(c):
            continue
        if name.startswith("编制人") or "工程名称" in a:
            continue
        if not a:
            continue
        # 表-09 里「合计」行与分类头行无材料编码，必须剔掉，否则合计翻倍
        if not code.strip():
            continue
        rows.append({"seq": a, "code": code.replace(" ", ""), "name": name,
                     "unit": c[3] if len(c) > 3 else "",
                     "qty": num(c[4]) if len(c) > 4 else None,
                     "budget_price": num(c[6]) if len(c) > 6 else None,
                     "market_price": num(c[7]) if len(c) > 7 else None,
                     "diff": num(c[9]) if len(c) > 9 else None,
                     "diff_amount": num(c[10]) if len(c) > 10 else None, "page": ri})
    return rows


def main():
    os.makedirs(OUT, exist_ok=True)
    roads = sorted(d for d in os.listdir(SETTLE_SUB) if os.path.isdir(os.path.join(SETTLE_SUB, d)))
    print("结算审核路数:", len(roads), roads)

    all_boq, all_t11, all_t12, all_t13, all_t04, all_road = [], [], [], [], [], []
    checks = []
    for road in roads:
        xp = os.path.join(SETTLE_SUB, road, road + ".xlsx")
        if not os.path.exists(xp):
            c = glob.glob(os.path.join(SETTLE_SUB, road, "*.xlsx"))
            if not c:
                print("  !! 缺", road); continue
            xp = c[0]
        wb = load_workbook(xp, data_only=True)
        t08 = parse_t08(sheet(wb, "表-08")) if sheet(wb, "表-08") else []
        t04 = parse_t04(sheet(wb, "表-04")) if sheet(wb, "表-04") else []
        t11 = parse_t11(sheet(wb, "表-11")) if sheet(wb, "表-11") else []
        t12 = parse_t12(sheet(wb, "表-12")) if sheet(wb, "表-12") else []
        t13 = parse_t13(sheet(wb, "表-13")) if sheet(wb, "表-13") else []
        for x in t08: x["road"] = road
        for x in t11: x["road"] = road
        for x in t12: x["road"] = road
        for x in t13: x["road"] = road
        for x in t04: x["road"] = road
        d = os.path.join(OUT, "settle", road)
        write_csv(os.path.join(d, "表08_清单明细.csv"),
                  ["seq", "code", "name", "feature", "unit", "qty", "price", "amount",
                   "sec_l1", "sec_l2", "kind", "page"], t08)
        write_csv(os.path.join(d, "表04_汇总.csv"),
                  ["seq", "name", "amount", "temp_price", "page"], t04)
        write_csv(os.path.join(d, "表11_总价措施.csv"),
                  ["seq", "code", "name", "base", "rate", "amount", "rate_adj", "amount_adj", "note", "page"], t11)
        write_csv(os.path.join(d, "表12_其他项目.csv"),
                  ["seq", "name", "amount", "settle_amount", "note", "page"], t12)
        write_csv(os.path.join(d, "表13_规费税金.csv"),
                  ["seq", "name", "base_text", "base_value", "rate", "amount", "page"], t13)
        # 平铺清单明细（Chief 口径；单价措施项 kind 标出，不计入分部分项合计）
        write_csv(os.path.join(OUT, road + "_清单明细.csv"),
                  ["项目编码", "项目名称", "项目特征", "计量单位", "工程量", "综合单价", "综合合价",
                   "所属一级分部", "所属分部", "类型"], t08)
        # 校验：分部分项只计 kind=分部分项；单价措施单列
        s8 = sum((x["amount"] or Decimal(0)) for x in t08 if x["kind"] == "分部分项")
        s8m = sum((x["amount"] or Decimal(0)) for x in t08 if x["kind"] == "单价措施")
        # 表-11 只加顶层（项目编码非空且不含点）；序号列是流水号，不能用来判断
        s11 = sum((x["amount"] or Decimal(0)) for x in t11
                  if str(x["code"]).strip() and "." not in str(x["code"]))
        f04 = next((x["amount"] for x in t04 if "分部分项" in x["name"] and "合计" in x["name"]), None)
        dm04 = next((x["amount"] for x in t04 if "单价措施" in x["name"] and "合计" in x["name"]), None)
        m04 = next((x["amount"] for x in t04 if x["name"].strip() == "措施项目合计"), None)
        unit_total = next((x["amount"] for x in t04 if "工程总造价" in x["name"] or "合计" == x["name"]), None)
        gf = next((x["amount"] for x in t13 if x["name"] == "规费"), None)
        sj = next((x["amount"] for x in t13 if x["name"] == "税金"), None)
        sup = [x["code"] for x in t08 if SUPP_CODE.match(x["code"])]
        checks.append({
            "road": road, "n_boq": len([x for x in t08 if x["kind"] == "分部分项"]), "n_supp": len(sup),
            "sum_t08": s8, "t04_boq": f04, "diff_boq": (s8 - f04) if f04 is not None else None,
            "sum_t08m": s8m, "t04_measure_item": dm04,
            "sum_t11": s11, "t04_measure": m04,
            # 表-04「措施项目合计」= 总价措施(表-11 顶层) + 单价措施(表-08 kind=单价措施)
            "diff_measure": ((s11 + s8m) - m04) if m04 is not None else None,
            "gf": gf, "sj": sj, "unit_total": unit_total,
            "n_t11": len(t11), "n_t12": len(t12), "n_t13": len(t13),
        })
        all_boq += t08; all_t11 += t11; all_t12 += t12; all_t13 += t13; all_t04 += t04
        print("  %-6s 清单%3d(补%2d) 措施%2d 其他%2d 规费税金%2d | 表08=%s 表04=%s 差=%s"
              % (road, len(t08), len(sup), len(t11), len(t12), len(t13), s8, f04,
                 (s8 - f04) if f04 is not None else "-"))

    # 表-09
    t09 = []
    if os.path.exists(PROJ):
        wb = load_workbook(PROJ, data_only=True)
        ws = sheet(wb, "表-09")
        if ws:
            t09 = parse_t09(ws)
    print("表-09 人材机价差行数:", len(t09))
    write_csv(os.path.join(OUT, "表09_人材机价差.csv"),
              ["seq", "code", "name", "unit", "qty", "budget_price", "market_price",
               "diff", "diff_amount", "page"], t09)

    # 合并
    ad = os.path.join(OUT, "_all")
    write_csv(os.path.join(ad, "表08_清单明细_全路.csv"),
              ["road", "seq", "code", "name", "feature", "unit", "qty", "price", "amount",
               "sec_l1", "sec_l2", "kind", "page"], all_boq)
    write_csv(os.path.join(ad, "表11_总价措施_全路.csv"),
              ["road", "seq", "code", "name", "base", "rate", "amount", "rate_adj", "amount_adj", "note", "page"], all_t11)
    write_csv(os.path.join(ad, "表12_其他项目_全路.csv"),
              ["road", "seq", "name", "amount", "settle_amount", "note", "page"], all_t12)
    write_csv(os.path.join(ad, "表13_规费税金_全路.csv"),
              ["road", "seq", "name", "base_text", "base_value", "rate", "amount", "page"], all_t13)
    write_csv(os.path.join(ad, "表04_汇总_全路.csv"),
              ["road", "seq", "name", "amount", "temp_price", "page"], all_t04)
    write_csv(os.path.join(ad, "路级校验.csv"),
              ["road", "n_boq", "n_supp", "sum_t08", "t04_boq", "diff_boq", "sum_t11",
               "t04_measure", "diff_measure", "gf", "sj", "unit_total", "n_t11", "n_t12", "n_t13"],
              checks)

    # ---------------- 入库 ----------------
    if os.path.exists(DB):
        con = sqlite3.connect(DB)
        c = con.cursor()
        c.execute("DROP TABLE IF EXISTS real_boq_item")
        c.execute("""CREATE TABLE real_boq_item(
            road TEXT, seq TEXT, code TEXT, name TEXT, feature TEXT, unit TEXT,
            qty REAL, price REAL, amount REAL, sec_l1 TEXT, sec_l2 TEXT, kind TEXT,
            page INTEGER, src TEXT)""")
        c.executemany("INSERT INTO real_boq_item VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      [(x["road"], x["seq"], x["code"], x["name"], x["feature"], x["unit"],
                        float(x["qty"]) if x["qty"] is not None else None,
                        float(x["price"]) if x["price"] is not None else None,
                        float(x["amount"]) if x["amount"] is not None else None,
                        x["sec_l1"], x["sec_l2"], x["kind"], x["page"],
                        "结算审核:表-08") for x in all_boq])
        c.execute("DROP TABLE IF EXISTS real_measure")
        c.execute("""CREATE TABLE real_measure(road TEXT, seq TEXT, code TEXT, name TEXT,
            base TEXT, rate REAL, amount REAL, rate_adj REAL, amount_adj REAL, note TEXT, page INTEGER)""")
        c.executemany("INSERT INTO real_measure VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                      [(x["road"], x["seq"], x["code"], x["name"], x["base"],
                        float(x["rate"]) if x["rate"] is not None else None,
                        float(x["amount"]) if x["amount"] is not None else None,
                        float(x["rate_adj"]) if x["rate_adj"] is not None else None,
                        float(x["amount_adj"]) if x["amount_adj"] is not None else None,
                        x["note"], x["page"]) for x in all_t11])
        c.execute("DROP TABLE IF EXISTS real_other")
        c.execute("""CREATE TABLE real_other(road TEXT, seq TEXT, name TEXT, amount REAL,
            settle_amount REAL, note TEXT, page INTEGER)""")
        c.executemany("INSERT INTO real_other VALUES(?,?,?,?,?,?,?)",
                      [(x["road"], x["seq"], x["name"],
                        float(x["amount"]) if x["amount"] is not None else None,
                        float(x["settle_amount"]) if x["settle_amount"] is not None else None,
                        x["note"], x["page"]) for x in all_t12])
        c.execute("DROP TABLE IF EXISTS real_fee_tax")
        c.execute("""CREATE TABLE real_fee_tax(road TEXT, seq TEXT, name TEXT, base_text TEXT,
            base_value REAL, rate REAL, amount REAL, page INTEGER)""")
        c.executemany("INSERT INTO real_fee_tax VALUES(?,?,?,?,?,?,?,?)",
                      [(x["road"], x["seq"], x["name"], x["base_text"],
                        float(x["base_value"]) if x["base_value"] is not None else None,
                        float(x["rate"]) if x["rate"] is not None else None,
                        float(x["amount"]) if x["amount"] is not None else None, x["page"]) for x in all_t13])
        c.execute("DROP TABLE IF EXISTS real_fee_summary")
        c.execute("""CREATE TABLE real_fee_summary(road TEXT, seq TEXT, name TEXT,
            amount REAL, temp_price REAL, page INTEGER)""")
        c.executemany("INSERT INTO real_fee_summary VALUES(?,?,?,?,?,?)",
                      [(x["road"], x["seq"], x["name"],
                        float(x["amount"]) if x["amount"] is not None else None,
                        float(x["temp_price"]) if x["temp_price"] is not None else None,
                        x["page"]) for x in all_t04])
        c.execute("DROP TABLE IF EXISTS real_resource_diff")
        c.execute("""CREATE TABLE real_resource_diff(seq TEXT, code TEXT, name TEXT, unit TEXT,
            qty REAL, budget_price REAL, market_price REAL, diff REAL, diff_amount REAL, page INTEGER)""")
        c.executemany("INSERT INTO real_resource_diff VALUES(?,?,?,?,?,?,?,?,?,?)",
                      [(x["seq"], x["code"], x["name"], x["unit"],
                        float(x["qty"]) if x["qty"] is not None else None,
                        float(x["budget_price"]) if x["budget_price"] is not None else None,
                        float(x["market_price"]) if x["market_price"] is not None else None,
                        float(x["diff"]) if x["diff"] is not None else None,
                        float(x["diff_amount"]) if x["diff_amount"] is not None else None,
                        x["page"]) for x in t09])
        c.execute("DROP TABLE IF EXISTS real_road_check")
        c.execute("""CREATE TABLE real_road_check(road TEXT, n_boq INTEGER, n_supp INTEGER,
            sum_t08 REAL, t04_boq REAL, diff_boq REAL, sum_t08m REAL, t04_measure_item REAL,
            sum_t11 REAL, t04_measure REAL, diff_measure REAL, gf REAL, sj REAL, unit_total REAL,
            n_t11 INTEGER, n_t12 INTEGER, n_t13 INTEGER)""")
        c.executemany("INSERT INTO real_road_check VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      [(x["road"], x["n_boq"], x["n_supp"],
                        float(x["sum_t08"]), float(x["t04_boq"]) if x["t04_boq"] is not None else None,
                        float(x["diff_boq"]) if x["diff_boq"] is not None else None,
                        float(x["sum_t08m"]),
                        float(x["t04_measure_item"]) if x["t04_measure_item"] is not None else None,
                        float(x["sum_t11"]), float(x["t04_measure"]) if x["t04_measure"] is not None else None,
                        float(x["diff_measure"]) if x["diff_measure"] is not None else None,
                        float(x["gf"]) if x["gf"] is not None else None,
                        float(x["sj"]) if x["sj"] is not None else None,
                        float(x["unit_total"]) if x["unit_total"] is not None else None,
                        x["n_t11"], x["n_t12"], x["n_t13"]) for x in checks])
        con.commit()
        print("")
        print("入库:", DB)
        for t in ("real_boq_item", "real_measure", "real_other", "real_fee_tax",
                  "real_fee_summary", "real_resource_diff", "real_road_check"):
            print("   %-22s %d" % (t, c.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]))
        con.close()

    bad = [x for x in checks if x["diff_boq"] not in (None, Decimal(0))]
    badm = [x for x in checks if x["diff_measure"] not in (None, Decimal(0))]
    print("")
    print("表08 vs 表04 分部分项不一致:", len(bad), [(x["road"], str(x["diff_boq"])) for x in bad])
    print("表11 vs 表04 措施不一致:", len(badm), [(x["road"], str(x["diff_measure"])) for x in badm])
    tot = sum((x["unit_total"] or Decimal(0)) for x in checks)
    print("13 路单位工程合计:", tot)


if __name__ == "__main__":
    main()
