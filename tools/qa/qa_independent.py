# -*- coding: utf-8 -*-
"""计价软件独立复算验收矩阵（计价测试 / out\\qa）。

与 tools\\qa\\qa_run.py（L1—L5 分层矩阵）**并存**，不读它的结论：
本脚本所有数字一律由自己从原始件重新解析／重新 SQL 复算，只用于判断，不引用任何他人结论。

矩阵
----
M1 数据层 · 13 本白改黑源表表间恒等式（表-04 / 08 / 11 / 13 自洽）
M2 数据层 · 库内 vs 源表同源差 = 0（project_summary / boq_item / measure_item / other_item）
M3 引擎层 · 清单合价 = 量 × 单价 独立复算（project.db 明细）
M4 数据层 · 审核书版 v1/v2 恒等式 + version_info 复算 + 【分部1】同源
M5 文书层 · 真实审核报告抽检 3 本（合盛路/丰源路/梧桐大道附属）
M6 发布层 · release\\release_selftest.py
M7 文书层 · tools\\reports\\verify_reports.py
M8 数据层 · 2004 取费五专业/行数/表达式闭包 + 2024 单位继承表可用性
M9 数据层 · 2004 真实工程取费表闭环（兴丰和园 6 本 xls）

用法
----
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\qa\\qa_independent.py
  ... --only m1,m4     只跑指定模块      --skip m6,m7     跳过慢模块
  ... --no-write       不落盘
产物：out\\qa\\indep_<时间戳>\\result.json；退出码 0=PASS 1=有 FAIL 2=用法错误
"""

import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import traceback
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.abspath(os.path.join(HERE, "..", ".."))
PY = sys.executable
sys.path.insert(0, os.path.join(HERE, "pylibs"))        # xlrd 2.0.2（2004 序列 .xls）
REAL_DIR = os.path.join(WS, "out", "projects", "real")
REPORTS = os.path.join(WS, "out", "reports")
QA_ROOT = os.path.join(WS, "out", "qa")
RESULTS, T0 = [], time.time()
Z, TOL = Decimal("0"), Decimal("0.02")   # Z 必须是真 0：曾用 0.005 当占位，会让「>0.004 判非零」全命中


# --------------------------------------------------------------------- 基础
def rec(area, name, status, detail="", expect=None, actual=None):
    RESULTS.append({"area": area, "name": name, "status": status,
                    "detail": detail, "expect": expect, "actual": actual})
    print("[%-4s] %-56s %s" % (status, name[:56], detail[:110]))
    return status


def d2(x):
    if x is None or x == "":
        return None
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def eq(a, b, tol=TOL):
    if a is None or b is None:
        return False
    return abs(Decimal(str(a)) - Decimal(str(b))) <= tol


def num(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return Decimal(str(v))
    s = str(v).strip().replace(",", "").replace("，", "")
    if not s or s in ("-", "—", "－"):
        return None
    try:
        return Decimal(s)
    except Exception:
        return None


def code_of(v):
    return re.sub(r"\s+", "", str(v or ""))


def ro(db):
    return sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)


def rows_of(path, prefix):
    """按 sheet 名前缀取全表行（只读）。"""
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    sn = next((n for n in wb.sheetnames if n.replace(" ", "").startswith(prefix)), None)
    rows = [list(r) for r in wb[sn].iter_rows(values_only=True)] if sn else []
    wb.close()
    return rows


def col(rows, h, kw, occ=0):
    hits = [i for i, v in enumerate(rows[h]) if kw in str(v or "")]
    return hits[occ] if len(hits) > occ else None


def projects():
    out = []
    if not os.path.isdir(REAL_DIR):
        return out
    for name in sorted(os.listdir(REAL_DIR)):
        db = os.path.join(REAL_DIR, name, "project.db")
        if not name.startswith("白改黑-") or name == "白改黑-项目级" or not os.path.exists(db):
            continue
        road, settle, audit = name.split("-", 1)[1], None, None
        try:
            c = ro(db)
            r = c.execute("select source_settle, source_audit, road from project limit 1").fetchone()
            if r:
                settle, audit, road = r[0], r[1], (r[2] or road)
            c.close()
        except Exception:
            pass
        out.append({"road": road, "db": db, "settle": settle, "audit": audit})
    return out


# --------------------------------------------------------------------- 源表解析
def parse_settle(path):
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    names = wb.sheetnames
    out = {"file": path, "t04_rows": [], "t11": {}, "t13": {},
           "t08_items": [], "t08_sections": [], "t08_pages": [], "t08_total": None}
    sheets = {n.split(" ")[0].split("　")[0]: n for n in names}

    def sheet(prefix):
        return next((n for n in names if n.replace(" ", "").startswith(prefix)), None)

    # 表-04（5.1/5.2/5.3 在「措施」「规费」两块重号 → 必须分块）
    s = sheet("表-04")
    if s:
        rows = [list(r) for r in wb[s].iter_rows(values_only=True)]
        h = next((i for i, r in enumerate(rows) if any("汇总内容" in str(v or "") for v in r)), 0)
        ac = col(rows, h, "金额") or 4
        block = "pre"
        for r in rows[h + 1:]:
            seq, label = str(r[0] or "").strip(), str(r[1] or "").strip()
            amt = num(r[ac]) if len(r) > ac else None
            if not seq and not label:
                continue
            if seq == "五":
                block = "gf"
            out["t04_rows"].append({"seq": seq, "label": label, "amount": amt, "block": block})

    # 表-11（层级在「项目编码」列）
    s = sheet("表-11")
    if s:
        rows = [list(r) for r in wb[s].iter_rows(values_only=True)]
        h = next((i for i, r in enumerate(rows) if any("序号" in str(v or "") for v in r)), 0)
        sc = col(rows, h, "项目编码") or 0
        nc, ac = col(rows, h, "项目名称"), col(rows, h, "金额")
        items, total = [], None
        for r in rows[h + 1:]:
            seq = str(r[sc] or "").strip()
            name = str(r[nc] or "").strip() if nc is not None else ""
            amt = num(r[ac]) if ac is not None else None
            if "合" in str(r[0] or "") and "计" in str(r[0] or ""):
                total = amt
                continue
            if name.startswith("编制人") or name.startswith("复核人"):
                continue
            if re.fullmatch(r"\d+(\.\d+)*", seq):
                items.append({"seq": seq, "name": name, "amount": amt})
        out["t11"] = {"items": items, "total": total}

    # 表-13
    s = sheet("表-13")
    if s:
        rows = [list(r) for r in wb[s].iter_rows(values_only=True)]
        h = next((i for i, r in enumerate(rows) if any("序号" in str(v or "") for v in r)), 0)
        nc, rc = col(rows, h, "项目名称"), col(rows, h, "费率")
        ac, bc = col(rows, h, "金额"), col(rows, h, "计算基数")
        for r in rows[h + 1:]:
            seq = str(r[0] or "").strip()
            if not re.fullmatch(r"\d+", seq):
                continue
            out["t13"][seq] = {"name": str(r[nc] or "").strip() if nc is not None else "",
                               "rate": num(r[rc]) if rc is not None else None,
                               "base": num(r[bc]) if bc is not None else None,
                               "amount": num(r[ac]) if ac is not None else None}

    # 表-08（含「单价措施」段，必须分段）
    s = sheet("表-08")
    if s:
        rows = [list(r) for r in wb[s].iter_rows(values_only=True)]
        h = next((i for i, r in enumerate(rows) if any("项目编码" in str(v or "") for v in r)), 0)
        cc, nc = col(rows, h, "项目编码"), col(rows, h, "项目名称")
        uc, qc = col(rows, h, "计量单位"), col(rows, h, "工程量")
        pc = col(rows, h, "综合单价") or col(rows, h + 1, "综合单价")
        ac = col(rows, h, "综合合价") or col(rows, h + 1, "综合合价")
        in_meas, page = False, []
        for r in rows[h + 1:]:
            seq = str(r[0] or "").strip()
            code = code_of(r[cc]) if cc is not None else ""
            name = str(r[nc] or "").strip() if nc is not None else ""
            amt = num(r[ac]) if ac is not None else None
            if "本页小计" in seq or "本页小计" in name:
                out["t08_pages"].append({"expect": amt, "sum": d2(sum(page))})
                page = []
                continue
            if "合" in seq and "计" in seq and not code:
                out["t08_total"] = amt
                continue
            if name == "分部分项合计" and out["t08_total"] is None:
                out["t08_total"] = amt
                continue
            if seq == "序号" or (not code and not amt):
                continue
            if code and (code[0].isdigit() or "B" in code):
                out["t08_items"].append(
                    {"seq": seq, "code": code, "name": name,
                     "unit": str(r[uc] or "").strip() if uc is not None else "",
                     "qty": num(r[qc]) if qc is not None else None,
                     "price": num(r[pc]) if pc is not None else None,
                     "amount": amt, "kind": "measure" if in_meas else "boq"})
                if amt is not None:
                    page.append(amt)
            elif name and amt is not None:
                if "措施" in name:
                    in_meas = True
                out["t08_sections"].append({"name": name, "amount": amt,
                                            "kind": "measure" if in_meas else "boq"})
    wb.close()
    return out


def parse_audit(path):
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    names = wb.sheetnames
    out = {"file": path, "fei1_rows": [], "items": [], "fei1_ok": False, "fendan_ok": False}

    s = next((n for n in names if n.startswith("【费1】")), None)
    if s:
        rows = [list(r) for r in wb[s].iter_rows(values_only=True)]
        for r in rows:
            seq, name = str(r[0] or "").strip(), str(r[1] or "").strip()
            if not name or name.startswith("编制人") or name.startswith("单位工程审核"):
                continue
            if not re.fullmatch(r"[\d.一二三四五六七八九十]+[a-z]?", seq) and "合计" not in name:
                continue
            out["fei1_rows"].append({"seq": seq, "label": name,
                                     "submit": num(r[4]) if len(r) > 4 else None,
                                     "audit": num(r[7]) if len(r) > 7 else None,
                                     "diff": num(r[8]) if len(r) > 8 else None})
        ok = tot = 0
        for v in out["fei1_rows"]:
            if v["submit"] is not None and v["audit"] is not None:
                tot += 1
                if v["diff"] is not None and eq(v["diff"], v["audit"] - v["submit"]):
                    ok += 1
        out["fei1_ok"] = tot > 0 and ok / tot >= 0.8

    s = next((n for n in names if n.startswith("【分部1】")), None)
    if s:
        rows = [list(r) for r in wb[s].iter_rows(values_only=True)]
        h = next((i for i, r in enumerate(rows) if any("综合合价" in str(v or "") for v in r)), 0)
        a_cols = [i for i, v in enumerate(rows[h]) if "综合合价" in str(v or "")]
        p_cols = [i for i, v in enumerate(rows[h]) if "综合单价" in str(v or "")]
        q_cols = [i for i, v in enumerate(rows[h]) if "工程量" in str(v or "")]
        dc = col(rows, h, "增减金额")
        if dc is None and h:
            dc = col(rows, h - 1, "增减金额")      # 「增减金额」在上层表头行
        if len(a_cols) >= 2 and len(p_cols) >= 2 and len(q_cols) >= 2:
            for r in rows[h + 1:]:
                seq = str(r[0] or "").strip()
                code = code_of(r[1]) if len(r) > 1 else ""
                name = str(r[2] or "").strip() if len(r) > 2 else ""
                if not code or name.startswith("编制人"):
                    continue
                if not (code[0].isdigit() or "B" in code):     # 跳过翻页重复表头
                    continue
                out["items"].append({
                    "seq": seq, "code": code, "name": name.split("\n")[0],
                    "qty1": num(r[q_cols[0]]), "price1": num(r[p_cols[0]]), "amt1": num(r[a_cols[0]]),
                    "qty2": num(r[q_cols[1]]), "price2": num(r[p_cols[1]]), "amt2": num(r[a_cols[1]]),
                    "diff": num(r[dc]) if dc is not None else None})
            ok = tot = 0
            for it in out["items"]:
                if it["amt1"] is not None and it["amt2"] is not None:
                    tot += 1
                    if it["diff"] is not None and eq(it["diff"], it["amt2"] - it["amt1"]):
                        ok += 1
            out["fendan_ok"] = tot > 0 and ok / tot >= 0.8
    wb.close()
    return out


def f1(d, seq, field="submit", after_gf=False):
    rows = d["fei1_rows"]
    start = 0
    if after_gf:
        start = next((i for i, r in enumerate(rows) if r["seq"] == "五"), 0)
    for r in rows[start:]:
        if r["seq"] == seq:
            return r[field]
    return None


def t04(s, seq=None, label_kw=None, block=None):
    for r in s["t04_rows"]:
        if seq is not None and r["seq"] != seq:
            continue
        if block is not None and r["block"] != block:
            continue
        if label_kw is not None and label_kw not in r["label"]:
            continue
        return r["amount"]
    return None


# ===================================================================== M1
def m1(projs):
    A = "数据层/源表恒等式"
    books = []
    for p in projs:
        if not p["settle"] or not os.path.exists(p["settle"]):
            rec(A, "M1 %s" % p["road"], "SKIP", "无 source_settle")
            continue
        s = parse_settle(p["settle"])
        one, two, three = t04(s, seq="一"), t04(s, seq="二"), t04(s, seq="三")
        msum, other = t04(s, label_kw="措施项目合计"), t04(s, seq="四")
        gf, tax, total = t04(s, seq="五"), t04(s, seq="六"), t04(s, seq="七")
        if one is None or total is None:
            rec(A, "M1 %s 关键行" % p["road"], "FAIL",
                "表-04 未取到一/七（%s/%s），无法判定" % (one, total))
            continue
        bad = []
        kids = [t04(s, seq=k, block="pre") for k in ("1.1", "1.2", "1.3")]
        kids = [k for k in kids if k is not None]
        if kids and not eq(sum(kids), one):
            bad.append("一(%.2f)≠Σ1.x(%.2f)" % (one, sum(kids)))
        if msum is not None and not eq((two or Z) + (three or Z), msum):
            bad.append("措施(%.2f)≠二+三(%.2f)" % (msum, (two or Z) + (three or Z)))
        if three is not None:
            ms = [t04(s, seq=k, block="pre") for k in ("5", "6", "6a")]
            ms = [x for x in ms if x is not None]
            if ms and not eq(sum(ms), three):
                bad.append("三(%.2f)≠5+6+6a(%.2f)" % (three, sum(ms)))
        if gf is not None:
            gs = [r["amount"] for r in s["t04_rows"]
                  if r["block"] == "gf" and re.fullmatch(r"5\.\d", r["seq"]) and r["amount"] is not None]
            if gs and not eq(sum(gs), gf):
                bad.append("规费(%.2f)≠Σ5.x(%.2f)" % (gf, sum(gs)))
        rate = next((v["rate"] for v in s["t13"].values()
                     if "税金" in v["name"] and v["rate"] is not None), Decimal("9"))
        base = one + (two or Z) + (three or Z) + (other or Z) + (gf or Z)
        if tax is not None and not eq(tax, d2(base * rate / 100)):
            bad.append("税金(%.2f)≠基数%.2f×%s%%" % (tax, base, rate))
        coef = None
        for c in (Decimal("1"), Decimal("0.945")):
            if eq(d2((base + (tax or Z)) * c), total):
                coef = c
                break
        if coef is None:
            bad.append("总造价(%.2f)≠Σ构成×1(%.2f) 且≠×0.945(%.2f)"
                       % (total, d2(base + (tax or Z)), d2((base + (tax or Z)) * Decimal("0.945"))))
        t11 = s["t11"]
        if t11.get("total") is not None and three is not None:
            if not eq(t11["total"], three):
                bad.append("表-11合计(%.2f)≠表-04三(%.2f)" % (t11["total"], three))
            top = [i["amount"] for i in t11["items"]
                   if re.fullmatch(r"\d", i["seq"]) and i["amount"] is not None]
            if top and not eq(sum(top), t11["total"]):
                bad.append("表-11合计(%.2f)≠Σ一级(%.2f)" % (t11["total"], sum(top)))
        t13 = s["t13"]
        if "1" in t13 and t13["1"]["amount"] is not None:
            sub = [t13[k]["amount"] for k in ("1.1", "1.2", "1.3")
                   if k in t13 and t13[k]["amount"] is not None]
            if sub and not eq(sum(sub), t13["1"]["amount"]):
                bad.append("表-13规费(%.2f)≠1.1+1.2+1.3(%.2f)" % (t13["1"]["amount"], sum(sub)))
        if "2" in t13 and t13["2"]["amount"] and t13["2"]["base"] and t13["2"]["rate"] is not None:
            if not eq(t13["2"]["amount"], d2(t13["2"]["base"] * t13["2"]["rate"] / 100)):
                bad.append("表-13税金(%.2f)≠基数×费率" % t13["2"]["amount"])
        items = s["t08_items"]
        boq = [i for i in items if i["kind"] == "boq"]
        mea = [i for i in items if i["kind"] == "measure"]
        if items:
            sb = sum(i["amount"] for i in boq if i["amount"] is not None)
            if not eq(sb, one):
                bad.append("表-08分部分项Σ(%.2f)≠一(%.2f)" % (sb, one))
            sm = sum(i["amount"] for i in mea if i["amount"] is not None)
            if not eq(sm, two or Z):
                bad.append("表-08单价措施Σ(%.2f)≠二(%.2f)" % (sm, two or 0))
            if s["t08_total"] is not None and not eq(s["t08_total"], one + (two or Z)):
                bad.append("表-08合计(%.2f)≠一+二(%.2f)" % (s["t08_total"], one + (two or Z)))
            for k in ("1.1", "1.2", "1.3"):
                a = t04(s, seq=k, block="pre")
                lab = next((r["label"] for r in s["t04_rows"]
                            if r["seq"] == k and r["block"] == "pre"), None)
                if a is None or not lab:
                    continue
                hit = [x for x in s["t08_sections"] if x["name"] == lab and x["kind"] == "boq"]
                if hit and not eq(hit[0]["amount"], a):
                    bad.append("表-08分部[%s](%.2f)≠表-04%s(%.2f)" % (lab, hit[0]["amount"], k, a))
            mism, nconv = [], 0
            for i in items:
                if i["qty"] is None or i["price"] is None or i["amount"] is None:
                    continue
                is_conv, _k = classify_conv(i["amount"], i["qty"], i["price"])
                if is_conv:
                    nconv += 1
                    continue
                exp = d2(i["qty"] * i["price"])
                if abs(exp - i["amount"]) > max(TOL, abs(i["amount"]) * Decimal("0.0001")):
                    mism.append("%s %s×%s=%.2f≠%.2f" % (i["code"], i["qty"], i["price"], exp, i["amount"]))
            if nconv:
                s["n_conv"] = nconv
            if mism:
                bad.append("逐行合价不符 %d 条：%s" % (len(mism), "；".join(mism[:3])))
            for pg in s["t08_pages"]:
                if pg["expect"] is not None and not eq(pg["expect"], pg["sum"]):
                    bad.append("本页小计(%.2f)≠页内Σ(%.2f)" % (pg["expect"], pg["sum"]))
        books.append({"road": p["road"], "one": one, "m": msum, "other": other, "gf": gf,
                      "tax": tax, "total": total, "three": three,
                      "n_boq": len(boq), "n_meas": len(mea), "coef": coef, "bad": bad})
        note = "表-04/08/11/13 自洽（分部分项 %d / 单价措施 %d）" % (len(boq), len(mea))
        if coef is not None and coef != Decimal("1"):
            note += "；总造价=Σ构成×%s（源表无显式下浮表达式，系数由数值反推）" % coef
        rec(A, "M1 %s 表间恒等式" % p["road"], "PASS" if not bad else "FAIL",
            "；".join(bad) if bad else note)
    return books


# ===================================================================== M2
def m2(projs, books):
    A = "数据层/库内vs源表"
    by = {b["road"]: b for b in books}
    for p in projs:
        b = by.get(p["road"])
        if not b:
            continue
        c = ro(p["db"])

        def srow(label):
            r = c.execute("select amount from project_summary where label=? order by id limit 1",
                          (label,)).fetchone()
            if r is None:
                r = c.execute("select amount from project_summary where label like ? order by id limit 1",
                              (label + "%",)).fetchone()
            return num(r[0]) if r and r[0] is not None else None

        bad = []
        for label, src in (("分部分项工程量清单计价合计", b["one"]), ("措施项目合计", b["m"]),
                           ("规费", b["gf"]), ("税金", b["tax"]), ("工程总造价", b["total"])):
            dbv = srow(label)
            if src is None and dbv is None:
                continue
            if not eq(dbv, src):
                bad.append("%s 库%s≠源%s" % (label, dbv, src))
        n, s = c.execute("select count(*), sum(ref_amount) from boq_item").fetchone()
        if b["one"] is not None and not eq(num(s), b["one"]):
            bad.append("boq_itemΣ(%s)≠一(%s)" % (num(s), b["one"]))
        if b["n_boq"] and n != b["n_boq"]:
            bad.append("清单条数 库%d≠源%d" % (n, b["n_boq"]))
        m1_ = num(c.execute("select sum(amount) from measure_item where level=1").fetchone()[0]) or Z
        m12 = num(c.execute("select sum(amount) from measure_item where level<=2").fetchone()[0]) or Z
        if b["three"] is not None and not eq(m1_, b["three"]):
            bad.append("measure_item一级Σ(%.2f)≠表-04三(%.2f)" % (m1_, b["three"]))
        if b["m"] is not None and not eq(m12, b["m"]):
            bad.append("measure_item 1~2级Σ(%.2f)≠措施合计(%.2f)" % (m12, b["m"]))
        o = num(c.execute("select sum(amount) from other_item").fetchone()[0]) or Z
        if not eq(o, b["other"] or Z):
            bad.append("other_itemΣ(%.2f)≠其他项目(%.2f)" % (o, b["other"] or 0))
        # 源表注释行不得当数据行导入（表-12 脚注）
        notes = c.execute("select seq,name from other_item where seq like '注%' or name like '注%'").fetchall()
        if notes:
            bad.append("other_item 混入注释行 %d 条：%s" % (len(notes), str(notes[0][0] or notes[0][1])[:40]))
        c.close()
        rec(A, "M2 %s 库内=源表（差0）" % p["road"], "PASS" if not bad else "FAIL",
            "；".join(bad) if bad else "5 个汇总点 + 明细 Σ 全部差 0.00")


# ===================================================================== M3
def classify_conv(amount, qty, price, tol=TOL):
    """判断一行是否为「换算/系数行」，返回 (是否换算行, 系数 k)。

    背景（2026-11-11）：40# 的 .gcs 导出里换/系数行的**单价列是换算前基价**，合价按换算后计，
    行内必然 Σ量×单价 ≠ Σ合价（40#建筑 72 行里 36 行如此）。若把这类行当错价，整本会误报。

    判据（两条同时满足才算换算行，写松等于把错价洗白）：
      ① 偏离容差：|k−1| 超出容差；
      ② 系数干净：k 恰好至多两位小数（k == k.quantize(0.01)），且 0.05 ≤ k ≤ 20。
    注意不能写成 k.quantize(0.01) == k.quantize(0.01) —— 那是恒等式，会把 1.2346 这种真错价放过去。
    """
    if qty is None or price is None or amount is None:
        return False, None
    base = qty * price
    if base == 0:
        return False, None
    k = Decimal(amount) / Decimal(base)
    if abs(k - 1) <= (tol / abs(base) if base else TOL):
        return False, k
    k2 = k.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if k2 == k and Decimal("0.05") <= k <= Decimal("20"):
        return True, k
    return False, k


def m3(projs):
    A = "引擎层/清单量价复算"
    for p in projs:
        c = ro(p["db"])
        rows = c.execute("select code,qty,ref_price,ref_amount from boq_item").fetchall()
        c.close()
        mism, noq, nop, n, nconv = [], 0, 0, 0, 0
        for code, qty, price, amt in rows:
            q, pr, a = num(qty), num(price), num(amt)
            if q is None:
                noq += 1
                continue
            if pr is None:
                nop += 1
                continue
            if a is None:
                mism.append("%s 合价空" % code)
                continue
            n += 1
            is_conv, k = classify_conv(a, q, pr)
            if is_conv:
                nconv += 1
                continue
            if abs(d2(q * pr) - a) > max(TOL, abs(a) * Decimal("0.0001")):
                mism.append("%s %s×%s=%.2f≠%.2f(k=%.4f)" % (code, q, pr, d2(q * pr), a, k))
        det = "复算 %d 条，不符 %d" % (n, len(mism))
        if nconv:
            det += "；其中换算/系数行 %d 条已按系数放过（不判错价）" % nconv
        if noq or nop:
            det += "；量缺 %d / 价缺 %d（待核实，不计复算）" % (noq, nop)
        if mism:
            det += "：" + "；".join(mism[:3])
        rec(A, "M3 %s 合价=量×单价" % p["road"], "PASS" if not mism else "FAIL", det)


# ===================================================================== M4
def m4(projs):
    A = "数据层/审核书v1v2"
    res = {}
    for p in projs:
        if not p["audit"] or not os.path.exists(p["audit"]):
            rec(A, "M4 %s" % p["road"], "SKIP", "无 source_audit")
            continue
        a = parse_audit(p["audit"])
        if not a["fei1_ok"]:
            rec(A, "M4 %s 【费1】布局" % p["road"], "SKIP", "增减≠审定-送审 命中率低，列布局未识别")
            continue
        bad = []
        rate, coef = Decimal("9"), Decimal("1")
        for r in rows_of(p["audit"], "【费1】"):
            lab = str(r[1] or "")
            for v in r:
                if not isinstance(v, str):
                    continue
                if "税金" in lab and "%" in v:
                    m = re.search(r"\*\s*([\d.]+)\s*%", v)
                    if m:
                        rate = Decimal(m.group(1))
                if "工程总造价" in lab and "*" in v:
                    m = re.search(r"\*\s*([01]\.\d+)", v)
                    if m:
                        coef = Decimal(m.group(1))
        for tag, fld in (("送审", "submit"), ("审定", "audit")):
            one = f1(a, "一", fld)
            secp = f1(a, "二", fld) or Z
            sect = f1(a, "三", fld) or Z
            oth = f1(a, "四", fld) or Z
            gf = f1(a, "五", fld)
            tax = f1(a, "六", fld)
            tot = f1(a, "七", fld)
            if gf is not None:
                subs = [f1(a, k, fld, after_gf=True) for k in ("5.1", "5.2", "5.3")]
                subs = [x for x in subs if x is not None]
                if subs and not eq(sum(subs), gf):
                    bad.append("%s规费(%.2f)≠Σ5.x(%.2f)" % (tag, gf, sum(subs)))
            if one is not None and tax is not None:
                base = one + secp + sect + oth + (gf or Z)
                if not eq(tax, d2(base * rate / 100)):
                    bad.append("%s税金(%.2f)≠基数%.2f×%s%%" % (tag, tax, base, rate))
            if one is not None and tot is not None:
                base = one + secp + sect + oth + (gf or Z) + (tax or Z)
                if not eq(tot, d2(base * coef)):
                    bad.append("%s总造价(%.2f)≠Σ%.2f×%s" % (tag, tot, base, coef))
        nd = sum(1 for r in a["fei1_rows"]
                 if r["submit"] is not None and r["audit"] is not None and r["diff"] is not None
                 and not eq(r["diff"], r["audit"] - r["submit"]))
        if nd:
            bad.append("【费1】增减不符 %d 行" % nd)
        if a["fendan_ok"] and a["items"]:
            s1 = sum(i["amt1"] for i in a["items"] if i["amt1"] is not None)
            s2 = sum(i["amt2"] for i in a["items"] if i["amt2"] is not None)
            o1, o2 = f1(a, "一", "submit"), f1(a, "一", "audit")
            p1, p2 = f1(a, "二", "submit") or Z, f1(a, "二", "audit") or Z
            # 部分审核书【分部1】把「单价措施」并入本表（滨江西路实测），差额应恰等于二
            if not eq(s1, o1):
                if eq(s1, o1 + p1):
                    rec(A, "M4 %s 【分部1】口径" % p["road"], "PASS",
                        "【分部1】Σ送审=一+二(%.2f)，该表含单价措施段（源表结构差异，非计算错）" % s1)
                else:
                    bad.append("【分部1】Σ送审(%.2f)≠【费1】一送审(%.2f)" % (s1, o1))
            if not eq(s2, o2):
                if eq(s2, o2 + p2):
                    pass
                else:
                    bad.append("【分部1】Σ审定(%.2f)≠【费1】一审定(%.2f)" % (s2, o2))
            m1b = m2b = md = 0
            for i in a["items"]:
                for qk, pk, ak, inc in (("qty1", "price1", "amt1", 1), ("qty2", "price2", "amt2", 2)):
                    if i[qk] is None or i[pk] is None or i[ak] is None:
                        continue
                    if abs(d2(i[qk] * i[pk]) - i[ak]) > max(TOL, abs(i[ak]) * Decimal("0.0001")):
                        if inc == 1:
                            m1b += 1
                        else:
                            m2b += 1
                if i["amt1"] is not None and i["amt2"] is not None and i["diff"] is not None:
                    if not eq(i["diff"], i["amt2"] - i["amt1"]):
                        md += 1
            if m1b or m2b or md:
                bad.append("【分部1】逐行不符：送审合价%d/审定合价%d/增减%d" % (m1b, m2b, md))
        c = ro(p["db"])
        vinfo = c.execute("select ver,label,a,m,o,gf,tax,total from version_info").fetchall()
        c.close()
        vbad = []
        for ver, label, av, mv, ov, gfv, taxv, totv in vinfo:
            av, mv, ov, gfv, taxv, totv = map(num, (av, mv, ov, gfv, taxv, totv))
            if totv is None:
                continue
            if gfv is None or taxv is None:
                vbad.append("%s 规费/税金缺源(%s/%s)→构成项无法复算" % (ver, gfv, taxv))
                continue
            base = (av or Z) + (mv or Z) + (ov or Z) + gfv + taxv
            hit = next((x for x in (Decimal("1"), Decimal("0.945")) if eq(d2(base * x), totv)), None)
            if hit is None:
                vbad.append("%s 复算%.2f≠total %.2f" % (ver, d2(base), totv))
            elif hit != Decimal("1"):
                vbad.append("") if False else None
        if vbad:
            bad.append("version_info：" + "；".join([x for x in vbad if x]))
        res[p["road"]] = a
        rec(A, "M4 %s 审核书 v1/v2 恒等式" % p["road"], "PASS" if not bad else "FAIL",
            "；".join(bad) if bad else "送审/审定 税金·总造价·增减·【分部1】全闭合（%d 清单）" % len(a["items"]))
    return res


# ===================================================================== M5
def m5(projs, m4res):
    A = "文书层/真实报告抽检"
    try:
        import pymupdf
    except Exception as e:
        rec(A, "M5 pymupdf", "SKIP", str(e))
        return
    for road in ("合盛路", "丰源路", "梧桐大道附属"):
        p = next((x for x in projs if x["road"] == road), None)
        a = m4res.get(road)
        if not p or not a:
            rec(A, "M5 %s" % road, "SKIP", "缺工程或审核书未解析")
            continue
        v1, v2 = f1(a, "七", "submit"), f1(a, "七", "audit")
        o1, o2 = f1(a, "一", "submit"), f1(a, "一", "audit")
        rpt = os.path.join(REPORTS, "real_audit", road, "竣工结算审核报告_%s.pdf" % road)
        if not os.path.exists(rpt):
            rec(A, "M5 %s 报告存在" % road, "FAIL", rpt)
            continue
        doc = pymupdf.open(rpt)
        text = "".join(doc[i].get_text() for i in range(doc.page_count))
        pages = doc.page_count
        doc.close()
        money = lambda x: "{:,.2f}".format(float(x))
        bad = []
        if v1 is not None and money(v1) not in text:
            bad.append("缺送审数 %s" % money(v1))
        if v2 is not None and money(v2) not in text:
            bad.append("缺审定数 %s" % money(v2))
        if v1 is not None and v2 is not None and money(abs(d2(v1 - v2))) not in text:
            bad.append("缺审减数 %s" % money(abs(d2(v1 - v2))))
        if o1 is not None and o2 is not None and money(abs(d2(o1 - o2))) not in text:
            bad.append("缺分部分项审减 %s" % money(abs(d2(o1 - o2))))
        n_src = len(a["items"])
        m = re.search(r"共\s*(\d+)\s*条清单", text)
        if not m:
            bad.append("未写清单条数")
        c = ro(p["db"])
        d = c.execute("select code,amount1,amount2,diff_amount from audit_diff").fetchall()
        c.close()
        # 条数口径：允许「全列」或「只列非零审减」，但句子的说法必须与所指数一致
        if m:
            got = int(m.group(1))
            nz = sum(1 for x in d if abs(num(x[3]) or Z) > Decimal("0.004"))
            if got == n_src:
                pass
            elif got == nz and nz != n_src:
                bad.append("报告称「共%d条清单」，实为源表%d条中非零审减%d条"
                           "→措辞口径漂移（非丢行，审减合计仍闭合）" % (got, n_src, nz))
            else:
                bad.append("报告条数%d≠源%d（也≠非零审减%d）" % (got, n_src, nz))
        if d:
            if len(d) != n_src:
                bad.append("audit_diff %d 行≠源 %d 条" % (len(d), n_src))
            sdf = sum(num(x[3]) or Z for x in d)
            if o1 is not None and o2 is not None and abs(abs(sdf) - abs(d2(o1 - o2))) > Decimal("0.05"):
                bad.append("audit_diffΣ(%.2f)≠分部分项审减(%.2f)" % (sdf, d2(o1 - o2)))
            src = {i["code"]: i for i in a["items"]}
            nm = 0
            nz = lambda x: num(x) if num(x) is not None else Z     # 源表空 = 合法 0
            for code, am1, am2, df in d:
                it = src.get(code_of(code))
                if it is None or not eq(nz(am1), nz(it["amt1"])) or not eq(nz(am2), nz(it["amt2"])):
                    nm += 1
            if nm:
                bad.append("audit_diff 与源表逐行不符 %d 条" % nm)
        cmp_ = os.path.join(REPORTS, "real_audit", road, "审减对比表_%s.pdf" % road)
        if not os.path.exists(cmp_):
            bad.append("审减对比表缺失")
        rec(A, "M5 %s 报告抽检" % road, "PASS" if not bad else "FAIL",
            "；".join(bad) if bad else
            "%d 页；送审 %s / 审定 %s / 审减 %.2f / %d 条；与源表、库内 audit_diff 差 0.00"
            % (pages, money(v1), money(v2), float(v1 - v2), n_src))


# ===================================================================== M6/M7
def run(cmd, timeout):
    t = time.time()
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, cwd=WS)
        return (r.returncode,
                (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace"),
                time.time() - t)
    except subprocess.TimeoutExpired:
        return -9, "TIMEOUT %ss" % timeout, time.time() - t


def m6():
    A = "发布层/release_selftest"
    s = os.path.join(WS, "release", "release_selftest.py")
    if not os.path.exists(s):
        rec(A, "M6 脚本存在", "SKIP", s)
        return
    rc, out, sec = run([PY, s], 1200)
    ok = rc == 0 and "RELEASE_SELFTEST=PASS" in out
    m = re.search(r"RELEASE_SELFTEST=(\w+) pass=(\d+) fail=(\d+)", out)
    det = ("pass=%s fail=%s 用时%.0fs" % (m.group(2), m.group(3), sec)) if m else \
        ((out.strip().splitlines() or [""])[-1][:180])
    rec(A, "M6 release_selftest（干净目录+Web+PDF）", "PASS" if ok else "FAIL", det)
    return out


def m7():
    A = "文书层/verify_reports"
    s = os.path.join(WS, "tools", "reports", "verify_reports.py")
    if not os.path.exists(s):
        rec(A, "M7 脚本存在", "SKIP", s)
        return
    rc, out, sec = run([PY, s], 600)
    ok = rc == 0 and "P4_VERIFY_RESULT=PASS" in out
    m = re.search(r"P4_VERIFY_RESULT=(\w+) bad=(\d+) 共 (\d+) 份", out)
    rec(A, "M7 verify_reports（10 份 PDF 关键数回读）", "PASS" if ok else "FAIL",
        ("%s 用时%.0fs" % (m.group(0), sec)) if m else (out.strip().splitlines() or [""])[-1][:180])
    if not ok:
        for ln in out.splitlines():
            if "缺失=" in ln and "缺失=无" not in ln:
                rec(A, "M7 失败明细", "FAIL", ln[:150])


# ===================================================================== M8
def m8():
    A = "数据层/底座恒等式"
    db = os.path.join(WS, "out", "gld_derived.sqlite")
    if os.path.exists(db):
        c = ro(db)
        n_prog = c.execute("select count(*) from fee_program_2004").fetchone()[0]
        n_row = c.execute("select count(*) from fee_row_2004").fetchone()[0]
        bad_n = c.execute("""select p.program_key,p.n_rows,(select count(*) from fee_row_2004 r
                             where r.program_id=p.id) k from fee_program_2004 p""").fetchall()
        bad_n = [x for x in bad_n if x[1] != x[2]]
        rec(A, "M8 2004 程序行数一致", "PASS" if not bad_n else "FAIL",
            "%d 程序 / %d 行；不一致 %d%s" % (n_prog, n_row, len(bad_n),
                                          ("：" + "; ".join("%s %s≠%s" % x for x in bad_n[:3])) if bad_n else ""))
        sp = {}
        for (x,) in c.execute("select specialty from fee_program_2004"):
            top = (x or "").split("/")[0]
            sp[top] = sp.get(top, 0) + 1
        rec(A, "M8 2004 五专业覆盖", "PASS" if len([k for k in sp if k]) >= 5 else "FAIL",
            "%d 个专业族：%s" % (len(sp), "、".join("%s×%d" % kv for kv in sorted(sp.items()))))
        rows = c.execute("""select p.id,p.program_key,r.cost_code,r.base_expr from fee_row_2004 r
                            join fee_program_2004 p on p.id=r.program_id""").fetchall()
        codes = {}
        for pid, _, code, _ in rows:
            codes.setdefault(pid, set()).add(str(code or "").strip())
        ATOMIC = {"RGF", "DECLF", "CLJC", "ZCF", "SBF", "JXF", "ZGJCLHJ", "FBF_ZJF",
                  "JSCS", "SL", "RS", "JE", "HJ", "ZJ", "QT", "AW", "FW"}
        dang, checked = [], 0
        for pid, key, code, expr in rows:
            if not expr:
                continue
            checked += 1
            for tok in set(re.findall(r"\b[A-Z]{1,2}\d{0,1}\b", str(expr))):
                if tok in ATOMIC or tok in codes.get(pid, set()):
                    continue
                dang.append("%s:%s→%s" % (str(key)[:20], code, tok))
        rec(A, "M8 2004 表达式引用闭包", "PASS" if not dang else "FAIL",
            "检查 %d 行；悬空引用 %d%s" % (checked, len(dang), ("：" + "; ".join(dang[:4])) if dang else ""))
        c.close()

    # ---- 派生库 real_other：13 路 × 8 行、伪行 0（数据侧 2026-11-11 提醒：只扫 project.db 会漏这处）
    if os.path.exists(db):
        c = ro(db)
        try:
            n = c.execute("select count(*) from real_other").fetchone()[0]
            roads = c.execute("select road, count(*) from real_other group by road").fetchall()
            fake = c.execute("""select count(*) from real_other
                                where coalesce(seq,'') like '注%' or coalesce(name,'') like '注%'
                                   or coalesce(seq,'')||coalesce(name,'')||coalesce(note,'') like '%此处不汇总%'"""
                             ).fetchone()[0]
            amt = c.execute("select count(*) from real_other where coalesce(amount,0)<>0 "
                            "or coalesce(settle_amount,0)<>0").fetchone()[0]
            bad = []
            if n != 104:
                bad.append("行数 %d≠104（13×8）" % n)
            if fake:
                bad.append("伪行 %d 条" % fake)
            if amt:
                bad.append("金额非空 %d 行（其他项目应为空=合法0）" % amt)
            rec(A, "M8 real_other 伪行与行数", "PASS" if not bad else "FAIL",
                "；".join(bad) if bad else "%d 行（%d 路），伪行 0，金额全空=合法 0"
                % (n, len(roads)))
        except sqlite3.Error as e:
            rec(A, "M8 real_other 可读", "SKIP", str(e))
        c.close()

    p = os.path.join(WS, "out", "std2024", "单位继承_2013.csv")
    if not os.path.exists(p):
        rec(A, "M8 2024 单位继承表可用", "FAIL", "缺 %s" % p)
        return
    import csv
    with open(p, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    codes = [r.get("2024编码", "").strip() for r in rows]
    dup = len(codes) - len(set(codes))
    nost = sum(1 for r in rows if not (r.get("状态") or "").strip())
    st = {}
    for r in rows:
        k = (r.get("状态") or "").strip()
        st[k] = st.get(k, 0) + 1
    pend = sum(v for k, v in st.items() if "待核实" in k or "冲突" in k)
    bad = [x for x in ("重复编码 %d" % dup if dup else "",
                       "状态空 %d" % nost if nost else "",
                       "空表" if not rows else "") if x]
    rec(A, "M8 2024 单位继承表可用", "PASS" if not bad else "FAIL",
        "%d 行/%d 唯一；状态：%s；待核实或冲突占比 %.1f%%（2024 不出审定件，符合口径）"
        % (len(rows), len(set(codes)),
           "、".join("%s×%d" % kv for kv in sorted(st.items(), key=lambda x: -x[1])[:6]),
           100.0 * pend / max(1, len(rows))))


# ===================================================================== M9
def m9():
    A = "数据层/2004真实工程"
    try:
        import xlrd
    except Exception as e:
        rec(A, "M9 xlrd", "SKIP", str(e))
        return
    d = os.path.join(WS, "samples", "兴丰和园5#")
    files = sorted(f for f in os.listdir(d) if f.endswith(".xls") and "统计表" not in f)
    for fn in files:
        try:
            wb = xlrd.open_workbook(os.path.join(d, fn))
            ws = wb.sheet_by_name("(1)工程造价取费表")
        except Exception as e:
            rec(A, "M9 %s" % fn[:34], "SKIP", "无取费表 %s" % e)
            continue
        tabs, cur, part = [], None, None
        for i in range(ws.nrows):
            v = [c.value for c in ws.row(i)]
            seq = str(v[0] or "").strip()
            name = str(v[1] or "").strip() if len(v) > 1 else ""
            if name.startswith("〖") and name.endswith("〗"):
                part = name.strip("〖〗")
                continue
            if seq == "一":                       # 每张取费表都从「一 直接工程费」起
                cur = {"part": part, "rows": {}}
                tabs.append(cur)
            if cur is None:
                continue
            amt = num(v[4]) if len(v) > 4 else None
            rate = num(v[3]) if len(v) > 3 else None
            if "造价合计" in name:
                cur["rows"]["合计"] = {"name": name, "rate": None, "amount": amt}
            elif seq:
                cur["rows"][seq] = {"name": name, "rate": rate, "amount": amt,
                                    "expr": str(v[2] or "") if len(v) > 2 else ""}
            elif name and cur["rows"]:
                cur["rows"][name[:8]] = {"name": name, "rate": rate, "amount": amt}
        bad = []
        for b in tabs:
            r = b["rows"]

            def g(k, f="amount"):
                return (r.get(k) or {}).get(f)

            one, ten, nine = g("一"), g("十"), g("九")
            aw, qt = g("AW") or Z, g("QT") or Z
            # 规费 = 该表「八 规费」计算式里点名的子项之和（土建 (3)+(4)、装饰 (6)+(7) 编号不同）
            expr8 = (r.get("八") or {}).get("expr") or ""
            refs = re.findall(r"\((\d+)\)", expr8)
            if g("八") is not None and refs:
                s8 = sum((g(k) or Z) for k in refs)
                if not eq(g("八"), s8):
                    bad.append("%s 规费(%.2f)≠%s(%.2f)" % (b["part"], g("八"), expr8, s8))
            if nine is not None and one is not None:
                base = sum([x for x in (g("一"), g("二"), g("三"), g("四"), g("五"),
                                        g("六"), g("七"), g("八")) if x is not None]) + qt + aw
                rate = g("九", "rate") or Z
                if not eq(nine, d2(base * rate / 100)):
                    bad.append("%s 税金(%.2f)≠基数%.2f×%s%%=%.2f"
                               % (b["part"], nine, base, rate, d2(base * rate / 100)))
            if ten is not None and one is not None:
                base = sum([x for x in (g("一"), g("二"), g("三"), g("四"), g("五"), g("六"),
                                        g("七"), g("八"), g("九")) if x is not None]) + qt + aw
                if not eq(ten, base):
                    bad.append("%s 工程费用(%.2f)≠Σ(一～九)+QT+AW(%.2f)" % (b["part"], ten, base))
            rl = g("十一")
            if rl is not None and ten is not None and nine is not None:
                rate = g("十一", "rate") or Z
                if not eq(rl, d2(-(ten - nine) * rate / 100)):
                    bad.append("%s 让利(%.2f)≠-(十-九)×%s%%" % (b["part"], rl, rate))
            hj = g("合计")
            if hj is not None and ten is not None and not eq(hj, ten + (rl or Z)):
                bad.append("%s 合计(%.2f)≠十+十一(%.2f)" % (b["part"], hj, ten + (rl or Z)))
        rec(A, "M9 %s 取费表闭环" % fn[:30], "PASS" if not bad else "FAIL",
            "；".join(bad) if bad else "%d 张取费表：十=Σ(一～九)、税金/规费/让利/合计全闭合" % len(tabs))


MODS = {"m1": "源表恒等式", "m2": "库内=源表", "m3": "清单复算", "m4": "审核书v1v2",
        "m5": "报告抽检", "m6": "release_selftest", "m7": "verify_reports",
        "m8": "底座恒等式", "m9": "2004真实工程", "m10": "入口切换"}


def m10_entry_switch():
    """D-06 守卫：有 ref_price 的工程上，`fee --mode auto` 必须 == `--mode direct`。

    cli.py:677 的条件带 `n_sub == 0`，工程里一旦有 boq_subitem，auto 就落到入口 A（compute_fee）。
    合盛路库内本来就有 2 条 P6.3 演示挂接 → **默认命令即崩**；若定额码恰好在库里，会安静算出
    另一个总造价（崩了看得见，算错看不见）。本项在临时副本上跑，不动正式工程库。
    """
    A = "引擎层/入口切换"
    src = os.path.join(REAL_DIR, "白改黑-合盛路")
    if not os.path.exists(os.path.join(src, "project.db")):
        rec(A, "M10 示例工程存在", "SKIP", src)
        return
    work = os.path.join(QA_ROOT, "_auto_entry")
    if os.path.exists(work):
        shutil.rmtree(work, ignore_errors=True)
    os.makedirs(QA_ROOT, exist_ok=True)
    shutil.copytree(src, work)
    cli = os.path.join(WS, "tools", "cli.py")

    def run(mode):
        r = subprocess.run([PY, cli, "fee", "--dir", work, "--mode", mode],
                           capture_output=True, cwd=WS)
        t = (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace")
        m = re.search(r"total=([\d.]+)", t)
        return r.returncode, (m.group(1) if m else None), t

    rc1, t1, _ = run("direct")
    rc2, t2, out2 = run("auto")
    if t1 is None:
        rec(A, "M10 direct 取数", "FAIL", "direct 未取到 total（rc=%s）" % rc1)
        return
    if rc2 == rc1 and t2 == t1:
        rec(A, "M10 auto == direct（%s）" % t1, "PASS", "两条入口同值，未被挂接切换")
        return
    why = ("崩溃 rc=%s（total 取不到）" % rc2) if t2 is None else \
          ("**total 变为 %s —— 静默换了算法**" % t2)
    tip = ""
    for ln in reversed(out2.strip().splitlines()):
        if ln.strip() and ("KeyError" in ln or "Error" in ln):
            tip = ln.strip()[:100]
            break
    rec(A, "M10 auto == direct（期望 %s）" % t1, "FAIL",
        "%s；修法：cli.py:677 判据改为 `n_ref > 0 → 入口 B`，忽略 n_sub，入口 A 须显式 --mode composed%s"
        % (why, ("；" + tip) if tip else ""))


def main(argv=None):
    ap = argparse.ArgumentParser(description="计价软件独立复算验收矩阵")
    ap.add_argument("--only", default="")
    ap.add_argument("--skip", default="")
    ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args(argv)
    only = {x.strip().lower() for x in a.only.split(",") if x.strip()}
    skip = {x.strip().lower() for x in a.skip.split(",") if x.strip()}
    todo = {k for k in MODS if (not only or k in only) and k not in skip}

    print("== 计价软件独立复算验收 %s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    print("== WS=%s PY=%s" % (WS, PY))
    projs = projects()
    print("== 真实工程 %d 本：%s" % (len(projs), "、".join(p["road"] for p in projs)))
    books, m4res = [], {}
    try:
        need_src = {"m1", "m2", "m4", "m5"} & todo
        if "m1" in todo:
            books = m1(projs)
        if "m2" in todo:
            if not books:
                books = m1(projs)
            m2(projs, books)
        if "m3" in todo:
            m3(projs)
        if "m4" in todo:
            m4res = m4(projs)
        if "m5" in todo:
            if not m4res:
                m4res = m4(projs)
            m5(projs, m4res)
        if "m6" in todo:
            m6()
        if "m7" in todo:
            m7()
        if "m8" in todo:
            m8()
        if "m9" in todo:
            m9()
        if "m10" in todo:
            m10_entry_switch()
    except Exception:
        rec("回归", "脚本异常", "FAIL", traceback.format_exc()[-500:])

    n = {"PASS": 0, "FAIL": 0, "SKIP": 0}
    for r in RESULTS:
        n[r["status"]] = n.get(r["status"], 0) + 1
    summary = ("QA_INDEPENDENT=%s pass=%d fail=%d skip=%d 用时%.1fs"
               % ("PASS" if n["FAIL"] == 0 else "FAIL", n["PASS"], n["FAIL"], n["SKIP"], time.time() - T0))
    print("\n" + summary)
    for r in [x for x in RESULTS if x["status"] == "FAIL"]:
        print("  FAIL: [%s] %s — %s" % (r["area"], r["name"], r["detail"][:200]))
    if not a.no_write:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        od = os.path.join(QA_ROOT, "indep_" + stamp)
        os.makedirs(od, exist_ok=True)
        with open(os.path.join(od, "result.json"), "w", encoding="utf-8") as f:
            json.dump({"ts": stamp, "ws": WS, "python": PY, "modules": sorted(todo),
                       "summary": n, "result": summary, "items": RESULTS},
                      f, ensure_ascii=False, indent=1)
        print("落盘：%s" % os.path.join(od, "result.json"))
    return 0 if n["FAIL"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
