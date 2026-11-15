# -*- coding: utf-8 -*-
"""兴丰和园 5#（2004 序列·定额计价工料法）xls → project.db，并做 REAL 链路清单级联调。

源：samples\\兴丰和园5#\\*.xls（神机妙算导出，表-01 工程预结算表 / 表-03 价差 / 表-04 造价取费表）
读取：tools\\136_xls_read.py（自写 OLE2+BIFF8，无第三方依赖）
单价等级：REAL（非换算行且 sjms 基价 = Σ消耗量×单价 与源单价一致）/ SRC_COPIED（换算变体「换」「^」，源表单价）/ PENDING（无记录）
产出：out\\projects\\real\\兴丰和园5#-2004\\project.db + out\\real_xingfeng\\导入_兴丰和园5#_报告.{md,json}

40#：只有 .gcs（无 xls）→ 登记「待解析」，不硬接。
"""
import argparse
import io
import importlib.util
import json
import os
import re
import shutil
import sqlite3
import sys
from decimal import Decimal

ROOT = r"D:\dsh\计价软件"
SRC = os.path.join(ROOT, "samples", "兴丰和园5#")
OUT_DIR = os.path.join(ROOT, "out", "projects", "real", "兴丰和园5#-2004")
OUT_REP = os.path.join(ROOT, "out", "real_xingfeng")
PY = r"D:\工作\audit\.venv\Scripts\python.exe"


def io_utf8():
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")


def D(x):
    return Decimal(str(x)) if x is not None else Decimal(0)


def num(v):
    if isinstance(v, (int, float, Decimal)):
        return Decimal(str(v))
    s = str(v or "").strip().replace(",", "")
    if not s:
        return None
    try:
        return Decimal(s)
    except Exception:
        return None


def load_mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# ---------------- 表解析 ----------------
XLS = load_mod("xlsread", os.path.join(ROOT, "tools", "136_xls_read.py"))
CLI = load_mod("jxjia_cli", os.path.join(ROOT, "tools", "cli.py"))


def parse_boq(grid):
    """表-01：序号|编号|名称|单位|数量|单价|工资单价|总价|工资总价。"""
    rows, subtotal = [], None
    for r in grid:
        cells = [str(x).strip() for x in r]
        if len(cells) < 8:
            continue
        c0, c1, name = cells[0], cells[1], cells[2]
        if re.fullmatch(r"\d+", c0) and c1 and num(r[7]) is not None:
            rows.append({"seq": c0, "code": c1, "name": name, "unit": cells[3],
                         "qty": num(r[4]), "price": num(r[5]),
                         "wage_price": num(r[6]), "total": num(r[7]),
                         "wage_total": num(r[8]) if len(r) > 8 else None})
        if "合" in name and "计" in name:
            v = num(r[7]) if len(r) > 7 else None
            if v is not None:
                subtotal = v
    return rows, subtotal


def parse_diff(grid):
    rows, subtotal = [], None
    for r in grid:
        cells = [str(x).strip() for x in r]
        if len(cells) < 9:
            continue
        c0, c1, name = cells[0], cells[1], cells[2]
        if re.fullmatch(r"\d+", c0) and c1 and num(r[8]) is not None:
            rows.append({"seq": c0, "code": c1, "name": name, "unit": cells[3],
                         "qty": num(r[4]), "base_price": num(r[5]),
                         "market_price": num(r[6]), "diff": num(r[7]), "amount": num(r[8])})
        if "合" in name and "计" in name:
            v = num(r[8]) if len(r) > 8 else None
            if v is not None:
                subtotal = v
    return rows, subtotal


def parse_fee_blocks(grid):
    blocks, cur = [], None
    for r in grid:
        cells = [str(x).strip() for x in r]
        joined = " ".join(cells)
        if "表-04" in joined:
            if cur:
                blocks.append(cur)
            cur = {"part": "", "fee": {}, "total": None}
            continue
        if cur is None:
            continue
        m = re.search(r"〖(.+?)〗", joined)
        if m:
            cur["part"] = m.group(1)
            continue
        name = cells[1] if len(cells) > 1 else ""
        val = num(r[4]) if len(r) > 4 else None
        if name:
            cur["fee"][name] = val
        if "合计" in name and val is not None:
            cur["total"] = val
    if cur:
        blocks.append(cur)
    return blocks


def find_grid(book, marker):
    for sn, grid in book.items():
        if any(marker in " ".join(str(x) for x in r) for r in grid):
            return grid
    return None


# ---------------- 单价等级 ----------------
def classify(row):
    """五级：REAL 可复算 / SRC_COPIED 换算变体源表价 / CONTRACT 合同价 / MATERIAL 材料行 / PENDING 无据。"""
    code = row["code"].replace(" ", "")
    name = row["name"]
    if ("合同价" in code) or ("合同价" in name):
        return "合同价", "CONTRACT", {"found": False}, "合同价项目：总价按合同价，不参与 量×价 与 基价 校验"
    base_code = code
    if base_code.endswith("换"):
        base_code = base_code[:-1]
    base_code = re.split(r"\^", base_code)[0]
    # 材料行：纯数字编码 或 名称含「主材」/「材料」且编码非定额形
    quota_like = bool(re.match(r"^[A-Za-z]{0,2}\d+-\d+", base_code))
    if (not quota_like) and (re.fullmatch(r"\d{6,}", base_code) or "主材" in name or code.startswith("主材")):
        return base_code, "MATERIAL", {"found": False}, "材料行：源表材料价，不参与定额基价复算"
    converted = ("换" in code) or ("^" in name) or ("[" in name)
    pr = CLI.lookup_quota_price(base_code)
    if converted:
        return base_code, "SRC_COPIED", pr, "换算变体（含「换」/「^」/「[」），源表单价，需先解换算再复算"
    if not pr["found"]:
        return base_code, "PENDING", pr, "sjms 定额库无该编号/无基价"
    if pr["grade"] != "REAL":
        return base_code, "PENDING", pr, pr.get("reason") or "基价与消耗量复算不一致"
    src_price = row["price"]
    base = D(pr["base"])
    tol = max(Decimal("0.02"), base * Decimal("0.0005"))
    if src_price is not None and abs(base - D(src_price)) <= tol:
        return base_code, "REAL", pr, ""
    return base_code, "SRC_COPIED", pr, "源表单价 %s ≠ sjms 基价 %s（%s）" % (
        src_price, pr["base"], pr.get("diff"))


# ---------------- 主流程 ----------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS project(
  id INTEGER PRIMARY KEY, name TEXT, boq_standard TEXT, tax_method TEXT, created_at TEXT,
  tax_confirmed_by TEXT, tax_confirmed_at TEXT, tax_basis TEXT,
  project_kind TEXT, road TEXT, project_name TEXT, price_grade TEXT,
  source_settle TEXT, source_audit TEXT, source_analysis TEXT, caliber TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS unit_project(
  id INTEGER PRIMARY KEY, code TEXT, name TEXT, boq_standard TEXT, tax_method TEXT,
  price_grade TEXT, amount_v1 NUMERIC, amount_v2 NUMERIC, amount_v3 NUMERIC, note TEXT);
CREATE TABLE IF NOT EXISTS boq_item(
  id INTEGER PRIMARY KEY, code TEXT UNIQUE, name TEXT, unit TEXT, qty NUMERIC,
  feature TEXT, ref_price NUMERIC, ref_amount NUMERIC, import_status TEXT, import_src TEXT,
  section TEXT, kind TEXT, src_row INTEGER,
  unit_code TEXT, quota_code TEXT, price_grade TEXT, price_note TEXT);
CREATE TABLE IF NOT EXISTS fee_item(
  id INTEGER PRIMARY KEY, name TEXT, base NUMERIC, rate NUMERIC, amount NUMERIC, src TEXT,
  seq TEXT, base_text TEXT, level INTEGER, src_row INTEGER);
CREATE TABLE IF NOT EXISTS check_result(
  id INTEGER PRIMARY KEY, name TEXT, expect TEXT, actual TEXT, diff TEXT, verdict TEXT);
CREATE TABLE IF NOT EXISTS operation_log(
  id INTEGER PRIMARY KEY, ts TEXT, action TEXT, target TEXT, payload TEXT, result TEXT, operator TEXT);
CREATE TABLE IF NOT EXISTS boq_subitem(
  id INTEGER PRIMARY KEY, item_id INTEGER, quota_code TEXT, content NUMERIC,
  price_grade TEXT, unit_price NUMERIC, price_src TEXT, updated_at TEXT,
  UNIQUE(item_id, quota_code));
CREATE TABLE IF NOT EXISTS conversion_instance(
  id INTEGER PRIMARY KEY, item_id INTEGER, cv_id TEXT, quota_code TEXT,
  status TEXT DEFAULT 'active', rule_uid TEXT, rule_desc TEXT, target TEXT, coef NUMERIC,
  basis_file TEXT, link_source TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS fee_result(
  id INTEGER PRIMARY KEY, regime TEXT, payload TEXT, total NUMERIC, created_at TEXT);
CREATE TABLE IF NOT EXISTS version_info(
  ver TEXT PRIMARY KEY, label TEXT, source_file TEXT, a NUMERIC, m NUMERIC, o NUMERIC,
  gf NUMERIC, tax NUMERIC, total NUMERIC, note TEXT);
CREATE TABLE IF NOT EXISTS resource_diff(
  id INTEGER PRIMARY KEY, unit_code TEXT, code TEXT, name TEXT, unit TEXT, qty NUMERIC,
  base_price NUMERIC, market_price NUMERIC, diff NUMERIC, amount NUMERIC);
"""


def build():
    os.makedirs(OUT_REP, exist_ok=True)
    if os.path.isdir(OUT_DIR):
        shutil.rmtree(OUT_DIR)
    os.makedirs(os.path.join(OUT_DIR, "out"), exist_ok=True)
    os.makedirs(os.path.join(OUT_DIR, "src"), exist_ok=True)
    db = os.path.join(OUT_DIR, "project.db")
    con = sqlite3.connect(db)
    con.executescript(SCHEMA)
    con.execute("""insert into project(name,boq_standard,tax_method,created_at,project_kind,
        road,project_name,price_grade,source_settle,source_audit,source_analysis,caliber,note)
        values(?,?,?,datetime('now'),?,?,?,?,?,?,?,?,?)""",
                ("兴丰和园5#（2004 定额计价）", "2004", "一般", "real", "兴丰和园5#",
                 "兴丰和园5#基础", "REAL", SRC, "", "", "2004定额工料法",
                 "2004 序列真实工程：神机妙算 xls（表-01/03/04），REAL 单价链路联调"))
    reports, checks_all, total_real = [], [], {"REAL": 0, "SRC_COPIED": 0, "CONTRACT": 0,
                                              "MATERIAL": 0, "PENDING": 0}
    files = [f for f in sorted(os.listdir(SRC)) if f.lower().endswith(".xls")]
    unit_no = 0
    grand = Decimal(0)
    for fn in files:
        path = os.path.join(SRC, fn)
        try:
            book = XLS.read_xls(path)
        except Exception as e:
            reports.append({"文件": fn, "error": str(e)})
            continue
        g1 = find_grid(book, "表-01")
        if not g1:
            reports.append({"文件": fn, "行数": 0, "note": "无 表-01"})
            continue
        rows, subtotal = parse_boq(g1)
        if not rows:
            reports.append({"文件": fn, "行数": 0, "note": "表-01 无数据行"})
            continue
        g4 = find_grid(book, "表-04")
        blocks = parse_fee_blocks(g4) if g4 else []
        g3 = find_grid(book, "表-03")
        diffs, diff_total = parse_diff(g3) if g3 else ([], None)

        unit_no += 1
        ucode = "U%02d" % unit_no
        con.execute("""insert into unit_project(code,name,boq_standard,tax_method,price_grade,
            amount_v1,amount_v2,amount_v3,note) values(?,?,?,?,?,?,?,?,?)""",
                    (ucode, fn.replace(".xls", ""), "2004", "一般", "REAL",
                     None, None, float(subtotal or 0), "xls 表-01 合计"))
        # 清单/定额行
        real = src = pend = contract = material = 0
        max_diff = Decimal(0)
        sum_amt = Decimal(0)
        bad_price = 0
        contract_rows = 0
        for i, r in enumerate(rows, 1):
            base_code, grade, pr, note = classify(r)
            if grade == "REAL":
                real += 1
                if r["price"] is not None and pr["found"]:
                    dd = abs(D(pr["base"]) - D(r["price"]))
                    max_diff = max(max_diff, dd)
            elif grade == "SRC_COPIED":
                src += 1
            elif grade == "CONTRACT":
                contract += 1
                contract_rows += 1
            elif grade == "MATERIAL":
                material += 1
            else:
                pend += 1
            if (grade != "CONTRACT" and r["qty"] is not None and r["price"] is not None
                    and r["total"] is not None):
                if abs(D(r["qty"]) * D(r["price"]) - D(r["total"])) > Decimal("0.01"):
                    bad_price += 1
            sum_amt += D(r["total"] or 0)
            # 同一 base_code 会有多行（换算变体），code 必须带序号才唯一，否则 insert or replace 会折叠
            code = "%s-%s-%s" % (ucode, r["seq"], base_code)
            con.execute("""insert or replace into boq_item(code,name,unit,qty,feature,ref_price,
                ref_amount,import_status,import_src,section,kind,src_row,unit_code,quota_code,
                price_grade,price_note) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (code, r["name"], r["unit"],
                         float(r["qty"]) if r["qty"] is not None else None, "",
                         float(r["price"]) if r["price"] is not None else None,
                         float(r["total"]) if r["total"] is not None else None,
                         "OK" if grade == "REAL" else grade, fn, "", "定额计价", i,
                         ucode, base_code, grade, note))
        total_real["REAL"] += real
        total_real["SRC_COPIED"] += src
        total_real["CONTRACT"] += contract
        total_real["MATERIAL"] += material
        total_real["PENDING"] += pend
        grand += sum_amt
        # 表-03 价差
        for x in diffs:
            con.execute("""insert into resource_diff(unit_code,code,name,unit,qty,base_price,
                market_price,diff,amount) values(?,?,?,?,?,?,?,?,?)""",
                        (ucode, x["code"], x["name"], x["unit"],
                         float(x["qty"] or 0), float(x["base_price"] or 0),
                         float(x["market_price"] or 0), float(x["diff"] or 0),
                         float(x["amount"] or 0)))
        # 表-04 取费
        for b in blocks:
            for nm, val in b["fee"].items():
                if val is None:
                    continue
                con.execute("""insert into fee_item(name,base,rate,amount,src,seq,base_text,
                    level,src_row) values(?,?,?,?,?,?,?,?,?)""",
                            (nm, None, None, float(val), fn, b.get("part", ""), "", 0, 0))
        # 校验
        def chk(name, expect, actual, tol=Decimal("0.01")):
            diff = (D(actual) - D(expect)) if None not in (expect, actual) else None
            ok = diff is not None and abs(diff) <= tol
            checks_all.append({"name": "U%02d %s" % (unit_no, name), "expect": str(expect),
                               "actual": str(actual),
                               "diff": str(diff) if diff is not None else "", "verdict": "PASS" if ok else "FAIL"})
            con.execute("insert into check_result(name,expect,actual,diff,verdict) values(?,?,?,?,?)",
                        (checks_all[-1]["name"], checks_all[-1]["expect"], checks_all[-1]["actual"],
                         checks_all[-1]["diff"], checks_all[-1]["verdict"]))

        chk("表-01 Σ行合价 = 合计", subtotal, sum_amt)
        chk("表-01 逐行 总价=数量×单价（不符 %d 行）" % bad_price, 0, bad_price)
        chk("REAL 行单价 = sjms 基价（最大差 ≤0.02，实测 %s）" % max_diff, 0,
            0 if max_diff <= Decimal("0.02") else 1)
        reports.append({"文件": fn, "行数": len(rows), "表01合计": str(subtotal),
                        "Σ行合价": str(sum_amt), "合价不符行": bad_price,
                        "REAL": real, "SRC_COPIED": src, "CONTRACT": contract,
                        "MATERIAL": material, "合同价行": contract_rows, "PENDING": pend,
                        "REAL最大差": str(max_diff),
                        "表-03价差行": len(diffs), "表-03合计": str(diff_total) if diff_total else None,
                        "表-04分块": len(blocks)})
    con.execute("update project set price_grade=? where id=1",
                ("REAL" if total_real["REAL"] else "PENDING",))
    con.commit()
    con.close()
    # 报告
    n_rows = sum(r.get("行数", 0) for r in reports)
    rep = {"工程": "兴丰和园5#", "源": SRC, "DB": db, "本数": len([r for r in reports if r.get("行数")]),
           "总行数": n_rows, "Σ表-01合计": str(grand), "单价等级": total_real,
           "逐本": reports, "checks": checks_all,
           "fail": [c["name"] for c in checks_all if c["verdict"] != "PASS"]}
    io.open(os.path.join(OUT_REP, "导入_兴丰和园5#_报告.json"), "w", encoding="utf-8").write(
        json.dumps(rep, ensure_ascii=False, indent=1))
    md = ["# 兴丰和园 5#（2004 定额计价）导入与 REAL 联调", "",
          "源：`samples\\兴丰和园5#\\*.xls`；库：`%s`" % db, "",
          "| 文件 | 行数 | 表-01 合计 | Σ行合价 | 合价不符 | REAL | SRC_COPIED | CONTRACT | MATERIAL | PENDING | REAL 最大差 |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in reports:
        if not r.get("行数"):
            continue
        md.append("| %s | %d | %s | %s | %d | %d | %d | %d | %d | %d | %s |" % (
            r["文件"], r["行数"], r["表01合计"], r["Σ行合价"], r["合价不符行"],
            r["REAL"], r["SRC_COPIED"], r["CONTRACT"], r["MATERIAL"], r["PENDING"],
            r["REAL最大差"]))
    md += ["", "**合计**：%d 行，Σ 表-01 = %s；单价等级 REAL %d / SRC_COPIED %d / CONTRACT %d / MATERIAL %d / PENDING %d；校验 FAIL %d。" % (
        n_rows, grand, total_real["REAL"], total_real["SRC_COPIED"], total_real["CONTRACT"],
        total_real["MATERIAL"], total_real["PENDING"], len(rep["fail"]))]
    if rep["fail"]:
        md.append("")
        md.append("FAIL：" + "、".join(rep["fail"]))
    io.open(os.path.join(OUT_REP, "导入_兴丰和园5#_报告.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("SUMMON rows=%d grand=%s REAL=%d SRC=%d CON=%d MAT=%d PEND=%d FAIL=%d"
          % (n_rows, grand, total_real["REAL"], total_real["SRC_COPIED"],
             total_real["CONTRACT"], total_real["MATERIAL"], total_real["PENDING"],
             len(rep["fail"])))
    for r in reports:
        if r.get("行数"):
            print("  %-46s 行=%-3d REAL=%-3d SRC=%-2d CON=%-2d MAT=%-2d PEND=%-2d 合价不符=%d REAL差=%s"
                  % (r["文件"][:46], r["行数"], r["REAL"], r["SRC_COPIED"], r["CONTRACT"],
                     r["MATERIAL"], r["PENDING"], r["合价不符行"], r["REAL最大差"]))
    print("XLS_2004_RESULT=%s" % ("PASS" if not rep["fail"] else "FAIL"))
    return 0 if not rep["fail"] else 1


# ---------------- 40# 待解析登记 ----------------
def scan_samples():
    samples = os.path.join(ROOT, "samples")
    reg = []
    for name in sorted(os.listdir(samples)):
        d = os.path.join(samples, name)
        if not os.path.isdir(d):
            continue
        xls = [f for f in os.listdir(d) if f.lower().endswith((".xls", ".xlsx"))]
        gcs = [f for f in os.listdir(d) if f.lower().endswith(".gcs")]
        if not xls and not gcs:
            continue
        status = "可导入" if xls else "待解析"
        note = ("xls %d 本" % len(xls)) if xls else (".gcs %d 个、无 xls：字符串表↔数值行未关联，等数据侧纯盲解" % len(gcs))
        reg.append({"工程": name, "xls": len(xls), "gcs": len(gcs),
                    "status": status, "note": note})
    out = os.path.join(ROOT, "out", "projects", "real", "_样本导入登记.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    io.open(out, "w", encoding="utf-8").write(json.dumps(
        {"扫描时间": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
         "条目": reg}, ensure_ascii=False, indent=1))
    print("样本登记：")
    for r in reg:
        print("  %-16s xls=%-2d gcs=%-2d %s  %s" % (r["工程"], r["xls"], r["gcs"], r["status"], r["note"]))
    print("REG=%s" % out)
    return 0


def main(argv=None):
    io_utf8()
    ap = argparse.ArgumentParser(description="兴丰和园5#(2004) xls → project.db + REAL 联调")
    ap.add_argument("--scan", action="store_true", help="扫描 samples，登记可导入/待解析")
    a = ap.parse_args(argv)
    if a.scan:
        return scan_samples()
    return build()


if __name__ == "__main__":
    sys.exit(main())
