# -*- coding: utf-8 -*-
"""jxjia CLI（P6 可用性 MVP）：建项目 / 导清单 / 组价 / 换算 / 取费 / 报表 / 导电子标书。

设计：每项目一个 SQLite（<dir>/project.db），计算复用 tools/engine/calc_boq_poc.py 的引擎函数，
报表复用 LibreOffice UNO（tools/libreoffice/lo_uno.py）；电子标书**只从 project.db 出**，
无任何隐式合成回退（演示必须显式 `export-xml --demo`，产物文件名带「演示合成」）。

子命令：
  init         --dir <proj> [--name] [--boq 2013|2024] [--tax 一般|简易]
  confirm-tax  --dir --tax 一般|简易 --basis "…" [--by]
  import-csv   --dir --csv
  add-quota    --dir --code --quota --content
  convert      --dir --code --cv
  fee          --dir [--regime 2013|2013j|2024|2024j]
  report       --dir
  export-xml   --dir [--version V3.5|V4.0] [--demo]
  status       --dir

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\cli.py fee --dir out\\demo_project
"""

import argparse
import csv
import importlib.util
import json
import os
import shutil
import tempfile
import sqlite3
import subprocess
import sys
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(WS, "tools", "engine"))

import calc_boq_poc as engine  # noqa: E402
import direct_source  # noqa: E402
import quota_lib  # noqa: E402

D = engine.D
money = engine.money
Q = engine.Q

SCHEMA = """
CREATE TABLE IF NOT EXISTS project(
  id INTEGER PRIMARY KEY, name TEXT, boq_standard TEXT DEFAULT '2013',
  tax_method TEXT DEFAULT '一般', created_at TEXT,
  tax_confirmed_by TEXT, tax_confirmed_at TEXT, tax_basis TEXT);
CREATE TABLE IF NOT EXISTS boq_item(
  id INTEGER PRIMARY KEY, code TEXT UNIQUE, name TEXT, unit TEXT, qty NUMERIC);
CREATE TABLE IF NOT EXISTS boq_subitem(
  id INTEGER PRIMARY KEY, item_id INTEGER, quota_code TEXT, content NUMERIC,
  UNIQUE(item_id, quota_code));
CREATE TABLE IF NOT EXISTS conversion_instance(
  id INTEGER PRIMARY KEY, item_id INTEGER, cv_id TEXT, quota_code TEXT,
  status TEXT DEFAULT 'active');
CREATE TABLE IF NOT EXISTS fee_result(
  id INTEGER PRIMARY KEY, regime TEXT, payload TEXT, total NUMERIC, created_at TEXT,
  last_log_id INTEGER);
"""

TAX_UNCONFIRMED_MSG = (
    "计税待确认（TAX_UNCONFIRMED）：本项目未确认「一般计税/简易计税」。\n"
    "计税方式是合同与纳税人属性，文件里推不出来（GBQ4 注释只有「增值税」，无一般/简易字段）。\n"
    "请先确认：jxjia confirm-tax --dir <项目> --tax 一般|简易 --basis \"合同条款或工程所在地\" --by <确认人>\n"
    "未确认前：不得导出电子标书、不得出审定报表。")


def _ensure_schema(con):
    """旧库迁移：project 表补计税确认三列（幂等）。"""
    cols = {d[1] for d in con.execute("pragma table_info(project)")}
    for col in ("tax_confirmed_by", "tax_confirmed_at", "tax_basis"):
        if col not in cols:
            con.execute("alter table project add column %s TEXT" % col)
    # fee_result 记「写这一行时最新的编辑日志 id」：相邻两行 total 之差因此可精确归因到
    # (log_before, log_after] 这段日志区间，而不是笼统的「两次取费之间的所有改动」。
    fcols = {d[1] for d in con.execute("pragma table_info(fee_result)")}
    if "last_log_id" not in fcols:
        con.execute("alter table fee_result add column last_log_id INTEGER")
    con.commit()


def _last_log_id(con):
    """写 fee_result 时记下当时最新编辑日志 id；无日志表/无行 → None（不猜）。"""
    try:
        r = con.execute("select max(id) from operation_log").fetchone()
        return r[0] if r and r[0] is not None else None
    except sqlite3.OperationalError:
        return None


def require_tax_confirmed(con):
    """计税未确认 → 抛 SystemExit（阻断导出 XML / 审定报表）。"""
    p = con.execute(
        "select tax_confirmed_by, tax_confirmed_at, tax_basis from project limit 1").fetchone()
    if not p or not p["tax_confirmed_by"] or not p["tax_confirmed_at"]:
        # 业务拒出（不是参数错）：显式给码，别靠 SystemExit(字符串) 的默认 1 巧合成立
        print(TAX_UNCONFIRMED_MSG, file=sys.stderr)
        raise SystemExit(1)
    return p


def _db(d):
    path = os.path.join(d, "project.db")
    if not os.path.exists(path):
        raise SystemExit("项目不存在（先 init）：%s" % path)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    _ensure_schema(con)
    return con


def cmd_confirm_tax(a):
    """人工确认计税方式（一般/简易）+ 依据 + 确认人，落库留痕。"""
    if a.tax not in ("一般", "简易"):
        raise SystemExit("--tax 只接受 一般 / 简易")
    if not (a.basis or "").strip():
        raise SystemExit("必须填 --basis（合同条款或工程所在地），不接受空依据")
    con = _db(a.dir)
    con.execute(
        "update project set tax_method=?, tax_confirmed_by=?, "
        "tax_confirmed_at=datetime('now'), tax_basis=?",
        (a.tax, (a.by or "manual").strip(), a.basis.strip()))
    con.commit()
    p = con.execute("select * from project limit 1").fetchone()
    con.close()
    print("OK confirm-tax project=%s tax=%s by=%s at=%s basis=%s" % (
        p["name"], p["tax_method"], p["tax_confirmed_by"],
        p["tax_confirmed_at"], p["tax_basis"]))
    return 0


def cmd_init(a):
    os.makedirs(os.path.join(a.dir, "out"), exist_ok=True)
    os.makedirs(os.path.join(a.dir, "src"), exist_ok=True)
    con = sqlite3.connect(os.path.join(a.dir, "project.db"))
    con.executescript(SCHEMA)
    _ensure_schema(con)
    if con.execute("select count(*) from project").fetchone()[0] == 0:
        con.execute("insert into project(name,boq_standard,tax_method,created_at)"
                    " values(?,?,?,datetime('now'))",
                    (a.name, a.boq, a.tax))
    cls = getattr(a, "classification", "") or ""
    if cls:
        cols = [r[1] for r in con.execute("PRAGMA table_info(project)")]
        if "classification_id" not in cols:
            con.execute("ALTER TABLE project ADD COLUMN classification_id TEXT")
        con.execute("update project set classification_id=? where id=(select min(id) from project)",
                    (cls,))
    con.commit()
    con.close()
    print("OK init dir=%s name=%s boq=%s tax=%s classification=%s"
          % (a.dir, a.name, a.boq, a.tax, cls or "未登记"))
    return 0


def _parse_comps(text):
    """'DE01:0.01|DE11:0.01' → [(DE01,0.01),(DE11,0.01)]

    含量必须是数字，在这里就挡：2026-11-16 实测传 'A6-29:2,A6-157:1'（逗号当分隔符）时，
    content='2,A6-157:1' 一路带到 _engine_amount_ex 才抛 decimal.InvalidOperation，
    界面表现为 HTTP 500 —— 输入错不该以栈的形式交出去。
    """
    out = []
    for part in (text or "").split("|"):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            code, content = part.split(":", 1)
        else:
            code, content = part, "1"
        code, content = code.strip(), content.strip()
        if not code:
            raise SystemExit("组价格式错误：%r 缺定额编号（格式 定额:含量，多个用 | 分隔）" % part)
        try:
            Decimal(content)
        except Exception:
            hint = "（多个组价请用 | 分隔，不是逗号）" if ("," in content or "，" in content) else ""
            raise SystemExit("组价格式错误：定额 %s 的含量 %r 不是数字%s"
                             % (code, content, hint))
        out.append((code, content))
    return out


def cmd_import(a):
    con = _db(a.dir)
    n_item = n_sub = n_cv = 0
    with open(a.csv, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            code = (r.get("编码") or "").strip()
            if not code:
                continue
            # 幂等：boq_item 的 code 没有唯一键，`insert or replace` 会追加一行而不是覆盖，
            # 于是重复导入时子目与换算成倍累积（2026-11-16 实测：第二次导入 11→22）。
            # 正确做法：先按 code 删旧清单及其从属行，再插入新的。
            for old_row in con.execute("select id from boq_item where code=?", (code,)).fetchall():
                con.execute("delete from boq_subitem where item_id=?", (old_row[0],))
                con.execute("delete from conversion_instance where item_id=?", (old_row[0],))
                con.execute("delete from boq_item where id=?", (old_row[0],))
            con.execute("insert into boq_item(code,name,unit,qty) values(?,?,?,?)",
                        (code, r.get("名称", ""), r.get("单位", ""), r.get("工程量", "0")))
            item_id = con.execute("select id from boq_item where code=?", (code,)).fetchone()[0]
            n_item += 1
            for q, content in _parse_comps(r.get("组价")):
                con.execute("insert into boq_subitem(item_id,quota_code,content) values(?,?,?)",
                            (item_id, q, content))
                n_sub += 1
            for cv in [x.strip() for x in (r.get("换算") or "").split("|") if x.strip()]:
                quota = engine.CONVERSIONS.get(cv, {}).get("quota", "")
                con.execute("insert into conversion_instance(item_id,cv_id,quota_code)"
                            " values(?,?,?)", (item_id, cv, quota))
                n_cv += 1
    con.commit()
    con.close()
    print("OK import items=%d subitems=%d conversions=%d csv=%s"
          % (n_item, n_sub, n_cv, a.csv))
    return 0


def _ensure_import_schema(con):
    """幂等补齐导入用列/表（不动既有产物结构）。"""
    cols = [r[1] for r in con.execute("PRAGMA table_info(boq_item)")]
    for name, typ in (("feature", "TEXT"), ("ref_price", "NUMERIC"), ("ref_amount", "NUMERIC"),
                      ("import_status", "TEXT"), ("import_src", "TEXT")):
        if name not in cols:
            con.execute("ALTER TABLE boq_item ADD COLUMN %s %s" % (name, typ))
    pcols = [r[1] for r in con.execute("PRAGMA table_info(project)")]
    for name, typ in (("project_kind", "TEXT"), ("road", "TEXT")):
        if name not in pcols:
            con.execute("ALTER TABLE project ADD COLUMN %s %s" % (name, typ))
    con.executescript("""
    CREATE TABLE IF NOT EXISTS import_log(
      id INTEGER PRIMARY KEY, source_file TEXT, sheet TEXT, header_row INTEGER,
      n_rows INTEGER, n_imported INTEGER, n_warn INTEGER, n_rejected INTEGER,
      checks TEXT, created_at TEXT);
    CREATE TABLE IF NOT EXISTS import_reject(
      id INTEGER PRIMARY KEY, batch_id INTEGER, code TEXT, name TEXT,
      row INTEGER, reason TEXT, detail TEXT);
    CREATE TABLE IF NOT EXISTS measure_item(
      id INTEGER PRIMARY KEY, code TEXT, name TEXT, amount NUMERIC,
      base TEXT, rate NUMERIC, src TEXT);
    CREATE TABLE IF NOT EXISTS other_item(
      id INTEGER PRIMARY KEY, seq TEXT, name TEXT, amount NUMERIC, src TEXT);
    CREATE TABLE IF NOT EXISTS fee_item(
      id INTEGER PRIMARY KEY, name TEXT, base NUMERIC, rate NUMERIC,
      amount NUMERIC, src TEXT);
    CREATE TABLE IF NOT EXISTS project_summary(
      id INTEGER PRIMARY KEY, label TEXT, amount NUMERIC, src TEXT);
    """)


def _parse_gbq_xls(path):
    """GBQ4 导出 .xls → 与 engine/boq_xlsx.parse() 同形状的 r。

    解析复用（不重写）：
      tools/import_/gbq_xls.py     BIFF8 记录链 → cells → to_rows
      tools/import_/gccp_xlsx.py   read_bill_rows（表头定位＋分节＋编码判定，唯一实现）
    本函数只做「行列表 → boq 条目字典」这一层适配。
    """
    import importlib.util

    def _load(name, rel):
        spec = importlib.util.spec_from_file_location(name, os.path.join(WS, rel))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    if WS not in sys.path:          # gccp_xlsx 用 `from tools.model.project import ...`
        sys.path.insert(0, WS)
    gx = _load("gbq_xls", os.path.join("tools", "import_", "gbq_xls.py"))
    cx = _load("gccp_xlsx", os.path.join("tools", "import_", "gccp_xlsx.py"))
    cells = gx.read_xls(path)
    rows, nr, nc = gx.to_rows(cells)
    sections = cx.read_bill_rows(rows)

    boq, total, bad_price, bad_code = [], 0, 0, 0
    seq = 0
    for sec in sections:
        for b in sec.bills:
            seq += 1
            qty = b.qty
            price = b.price
            amount = b.amount
            amount_calc = (qty * price) if (qty is not None and price is not None) else None
            diff = None
            if amount is not None and amount_calc is not None and (amount or amount_calc):
                diff = amount - amount_calc
            code_ok = bool(cx.CODE_RE.match(b.code or ""))
            if not code_ok:
                bad_code += 1
            if not price:
                bad_price += 1
            total += amount or 0
            def _f(v):
                return None if v is None else float(v)

            boq.append({"code": b.code, "name": b.name, "feature": b.feature,
                        "unit": b.unit, "qty": _f(qty), "price": _f(price), "amount": _f(amount),
                        "amount_calc": _f(amount_calc), "amount_diff": _f(diff),
                        "code_ok": code_ok, "row": seq, "section": sec.name})
    return {"sheets": {"表-08": {"type": "清单表", "header_row": 0,
                                 "source": "gbq-xls", "rows": nr, "cols": nc}},
            "boq": boq,
            "checks": {"collect_sheets": ["表-08"], "bad_price_rows": bad_price,
                       "bad_code_rows": bad_code, "total_ok": len(boq) - bad_code,
                       "sum_amount": float(total)},
            "summary": {"cells": len(cells), "rows": nr, "cols": nc,
                        "sections": [s.name for s in sections]},
            "aux": {}}


def cmd_import_boq_xlsx(a):
    """导入广联达导出 Excel（清单表）→ project.db；三条硬校验 + 脏数据分类留痕。"""
    spec = importlib.util.spec_from_file_location(
        "boq_xlsx", os.path.join(WS, "tools", "engine", "boq_xlsx.py"))
    bx = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bx)
    if not a.xlsx:
        raise SystemExit("用法错：必须给 --xlsx 或 --file")
    if not os.path.exists(a.xlsx):
        raise SystemExit("文件不存在：%s" % a.xlsx)
    if getattr(a, "fmt", "xlsx") == "gbq-xls":
        r = _parse_gbq_xls(a.xlsx)
    else:
        r = bx.parse(a.xlsx)
    if not r["boq"]:
        print("IMPORT_BOQ_XLSX file=%s 未识别到清单表（sheets=%s）"
              % (os.path.basename(a.xlsx), ",".join("%s:%s" % (k, v["type"]) for k, v in r["sheets"].items())))
        return 1

    con = _db(a.dir)
    _ensure_import_schema(con)
    batch = con.execute(
        "insert into import_log(source_file,sheet,header_row,n_rows,n_imported,n_warn,n_rejected,"
        "checks,created_at) values(?,?,?,?,0,0,0,'',datetime('now'))",
        (os.path.abspath(a.xlsx), ",".join(r["checks"]["collect_sheets"]),
         [v["header_row"] for v in r["sheets"].values() if v["type"] == "清单表"][0],
         len(r["boq"]))).lastrowid
    exist = set(code for (code,) in con.execute("select code from boq_item"))
    seen_file = set()          # 本文件内重复 → 拒收；库内已有同编码 → 覆盖（幂等重导）
    imported = warns = rejected = replaced = 0
    rows_report = []
    for it in r["boq"]:
        code, name = it["code"], it["name"]
        reason = None
        if not it["code_ok"]:
            reason = "CODE_ILLEGAL"
        elif code in seen_file:
            reason = "DUP_CODE"
        elif it["qty"] is not None and it["qty"] < 0:
            reason = "QTY_NEG"
        seen_file.add(code)
        if reason:
            rejected += 1
            con.execute("insert into import_reject(batch_id,code,name,row,reason,detail)"
                        " values(?,?,?,?,?,?)",
                        (batch, code, name, it["row"], reason,
                         "编码不合法" if reason == "CODE_ILLEGAL" else
                         "重复编码" if reason == "DUP_CODE" else "工程量为负 %.4f" % it["qty"]))
            rows_report.append({"row": it["row"], "code": code, "name": name,
                                "verdict": "REJECT:" + reason})
            continue
        warn = None
        if it["amount_diff"] is not None and abs(it["amount_diff"]) > 0.01:
            warn = "AMOUNT_MISMATCH"
        elif it["price"] == 0:
            warn = "NO_PRICE"
        if warn:
            warns += 1
        if code in exist:
            replaced += 1
        imported += 1
        con.execute(
            "insert or replace into boq_item(code,name,unit,qty,feature,ref_price,ref_amount,"
            "import_status,import_src) values(?,?,?,?,?,?,?,?,?)",
            (code, name, it["unit"], it["qty"], it["feature"], it["price"], it["amount"],
             warn or "OK", os.path.basename(a.xlsx)))
        rows_report.append({"row": it["row"], "code": code, "name": name, "unit": it["unit"],
                            "qty": it["qty"], "price": it["price"], "amount": it["amount"],
                            "amount_calc": it["amount_calc"], "amount_diff": it["amount_diff"],
                            "verdict": warn or "OK"})
    con.execute("update import_log set n_imported=?,n_warn=?,n_rejected=?,checks=? where id=?",
                (imported, warns, rejected,
                 json.dumps({"bad_price_rows": r["checks"]["bad_price_rows"],
                             "bad_code_rows": r["checks"]["bad_code_rows"],
                             "total_ok": r["checks"]["total_ok"],
                             "sum_amount": r["checks"]["sum_amount"],
                             "collect_sheets": r["checks"]["collect_sheets"]},
                            ensure_ascii=False), batch))
    # ---- 辅助表：表-11 措施 / 表-12 其他 / 表-13 规费税金 / 表-04 汇总（直价计费入口用）----
    aux = r.get("aux") or {}
    src = os.path.basename(a.xlsx)
    for t in ("measure_item", "other_item", "fee_item", "project_summary"):
        con.execute("delete from %s" % t)
    for m in aux.get("measures", []):
        con.execute("insert into measure_item(code,name,amount,base,rate,src)"
                    " values(?,?,?,?,?,?)",
                    (m.get("code"), m.get("name"), m.get("amount"),
                     str(m.get("base") or ""), m.get("rate"), src))
    for o in aux.get("others", []):
        con.execute("insert into other_item(seq,name,amount,src) values(?,?,?,?)",
                    (o.get("seq"), o.get("name"), o.get("amount"), src))
    for f in aux.get("fees", []):
        con.execute("insert into fee_item(name,base,rate,amount,src) values(?,?,?,?,?)",
                    (f.get("name"), f.get("base"), f.get("rate"), f.get("amount"), src))
    summary04 = list(aux.get("summary04", []))
    if not any("其他项目" in str(s.get("name") or "") for s in summary04):
        # Chief 契约：其他项目=0 必须有显式汇总行，不许用「表不存在」当 0
        summary04.append({"name": "四 其他项目清单计价合计（源行金额为空 → 0）", "amount": 0})
    for s in summary04:
        con.execute("insert into project_summary(label,amount,src) values(?,?,?)",
                    (s.get("name"), s.get("amount"), src))
    # 审核书导入 = 真实工程（入口 B），Web 据此挂「待核实」直价块
    road = os.path.splitext(os.path.basename(a.xlsx))[0]
    con.execute("update project set project_kind='real', road=? where id="
                "(select min(id) from project)", (road,))
    con.commit()
    con.close()

    out = os.path.join(a.dir, "out")
    os.makedirs(out, exist_ok=True)
    rep = {"file": os.path.abspath(a.xlsx), "batch": batch, "sheets": r["sheets"],
           "checks": {k: v for k, v in r["checks"].items()
                      if k not in ("bad_price_sample", "bad_code_sample")},
           "imported": imported, "warn": warns, "rejected": rejected,
           "rows": rows_report, "summary": r["summary"]}
    with open(os.path.join(out, "import_boq_xlsx.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)

    print("IMPORT_BOQ_XLSX file=%s sheets=%s" % (os.path.basename(a.xlsx),
          ",".join("%s:%s" % (k, v["type"]) for k, v in r["sheets"].items())))
    print("  boq_rows=%d imported=%d（覆盖原有 %d）warn=%d rejected=%d  合计=%s"
          % (len(r["boq"]), imported, replaced, warns, rejected, r["checks"]["sum_amount"]))
    for row in rows_report:
        if row["verdict"] not in ("OK",):
            d = ("  差 %+.2f" % row["amount_diff"]) if row.get("amount_diff") else ""
            print("  %-22s row=%-3d %-14s %s%s"
                  % (row["verdict"], row["row"], row["code"], row["name"], d))
    rep["replaced"] = replaced
    with open(os.path.join(out, "import_boq_xlsx.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    print("  %s" % ("IMPORT_RESULT=PASS（清单表已入 project.db；脏数据已分类留痕）"
                    if imported else "IMPORT_RESULT=FAIL（无可导入行）"))
    return 0 if imported else 1


def cmd_add_quota(a):
    con = _db(a.dir)
    code = a.code
    if code.isdigit() is False and code not in [c for c in []]:
        pass
    # 允许传 6 位或 12 位前缀：按前缀匹配
    row = con.execute("select id,code from boq_item where code=? or code like ?",
                      (code, code + "%")).fetchone()
    if not row:
        raise SystemExit("清单不存在：%s" % code)
    con.execute("insert or replace into boq_subitem(item_id,quota_code,content)"
                " values(?,?,?)", (row["id"], a.quota, a.content))
    con.commit()
    con.close()
    print("OK add-quota item=%s quota=%s content=%s" % (row["code"], a.quota, a.content))
    return 0


def cmd_convert(a):
    con = _db(a.dir)
    row = con.execute("select id,code from boq_item where code=? or code like ?",
                      (a.code, a.code + "%")).fetchone()
    if not row:
        raise SystemExit("清单不存在：%s" % a.code)
    cv = engine.CONVERSIONS.get(a.cv)
    if not cv:
        raise SystemExit("换算不存在：%s（可用：%s）"
                         % (a.cv, ",".join(engine.CONVERSIONS)))
    con.execute("insert into conversion_instance(item_id,cv_id,quota_code,status)"
                " values(?,?,?, 'active')", (row["id"], a.cv, cv["quota"]))
    con.commit()
    con.close()
    print("OK convert item=%s cv=%s（%s → %s）"
          % (row["code"], a.cv, cv["source"], cv["rule"]))
    print("  本命令只落换算实例，不重算单价；单价与合价请用 fee 重算后再看")
    _op_json(ok=True, action="convert", item=row["code"], cv=a.cv,
             quota=cv["quota"], rule=cv["rule"], price_unchanged=True,
             hint="单价未变属正常：convert 只写实例，fee 才重算")
    return 0


def _load(con):
    items = []
    for r in con.execute("select * from boq_item order by id"):
        subs = []
        for s in con.execute("select * from boq_subitem where item_id=? order by id",
                             (r["id"],)):
            cvs = [x["cv_id"] for x in con.execute(
                "select cv_id from conversion_instance where item_id=? and status='active'"
                " and quota_code=?", (r["id"], s["quota_code"]))]
            subs.append((s["quota_code"], str(s["content"]), cvs))
        keys = r.keys()
        items.append({"id": r["id"], "code": r["code"], "name": r["name"], "unit": r["unit"],
                      "qty": str(r["qty"]), "subs": subs,
                      "feature": r["feature"] if "feature" in keys else "",
                      "ref_price": (str(r["ref_price"]) if "ref_price" in keys
                                    and r["ref_price"] is not None else None),
                      "ref_amount": (str(r["ref_amount"]) if "ref_amount" in keys
                                     and r["ref_amount"] is not None else None),
                      "import_status": r["import_status"] if "import_status" in keys else None})
    return items


# project_summary 的段落头（按出现顺序切换当前段）。真实广联达导出件的固定结构：
#   分部分项… → 措施项目合计 → 单价措施项目清单计价合计 → 总价措施项目清单计价合计
#   → 其他项目清单计价合计 → 规费 → 税金 → 工程总造价
SUMMARY_SECTIONS = (
    ("分部分项", ("分部分项工程量清单计价合计", "分部分项工程费")),
    ("措施", ("措施项目合计",)),
    ("单价措施", ("单价措施项目清单计价合计", "单价措施项目费")),
    ("总价措施", ("总价措施项目清单计价合计", "总价措施项目费")),
    ("其他项目", ("其他项目清单计价合计", "其他项目费")),
    ("规费", ("规费",)),
    ("税金", ("税金",)),
    ("总造价", ("工程总造价", "总造价")),
)
LABOR_ALIASES = ("其中：定额人工费", "单价措施人工费", "单价措施人工", "定额人工费")
MACHINE_ALIASES = ("其中：定额机械费", "单价措施机械费", "定额机械费")


def _summary_map(con):
    """按**段归属**取汇总项（唯一实现）。

    返回 {"B","B1","O","C","I","K","总造价","A"} 与 {"来源":{键:标签}, "段":{键:段名}}；
    取不到的值是 None（缺源），不是 0。
    为什么不按标签子串：真实件里「其中：定额人工费」在同一库出现两次（分部分项段有值、
    单价措施段 NULL），子串匹配会抓到前者，把分部分项人工费当成单价措施人工费。
    """
    if "project_summary" not in _tables(con):
        return {}, {}, {}
    rows = [(r["id"], str(r["label"] or ""), r["amount"])
            for r in con.execute("select id,label,amount from project_summary order by id")]
    out, src, sect = {}, {}, {}
    cur = None
    for _id, label, amount in rows:
        hit_head = None
        for name, needles in SUMMARY_SECTIONS:
            if any(n in label for n in needles):
                hit_head = name
                break
        if hit_head:
            cur = hit_head
            if hit_head == "单价措施":
                out.setdefault("B", amount); src.setdefault("B", label); sect.setdefault("B", cur)
            elif hit_head == "总价措施":
                out.setdefault("C", amount); src.setdefault("C", label); sect.setdefault("C", cur)
            elif hit_head == "其他项目":
                out.setdefault("O", amount); src.setdefault("O", label); sect.setdefault("O", cur)
            elif hit_head == "规费":
                out.setdefault("I", amount); src.setdefault("I", label); sect.setdefault("I", cur)
            elif hit_head == "税金":
                out.setdefault("K", amount); src.setdefault("K", label); sect.setdefault("K", cur)
            elif hit_head == "总造价":
                out.setdefault("总造价", amount); src.setdefault("总造价", label)
            elif hit_head == "分部分项":
                out.setdefault("A", amount); src.setdefault("A", label); sect.setdefault("A", cur)
            continue
        if cur == "单价措施" and any(a == label.strip() for a in LABOR_ALIASES):
            out.setdefault("B1", amount); src.setdefault("B1", label); sect.setdefault("B1", cur)
        elif cur == "单价措施" and any(a == label.strip() for a in MACHINE_ALIASES):
            out.setdefault("B1_machine", amount); src.setdefault("B1_machine", label)
    return out, src, sect


def compute_fee(con, regime):
    """取费主体（无副作用，不写库）。返回结构化结果，供 CLI / Web 共用。

    硬约束（2026-11-16）：**返回值里的 None 一律不许经过 str()**——`str(None)` 会得到
    字符串 'None'，让“没有值”看起来像“有值”，下游每个调用方都得自己防。
    统一用 _s()：None → None，其余 → str。
    """
    def _s(v):
        return None if v is None else str(v)
    items = _load(con)
    unmatched = []          # 定额码不在引擎库的子目（不当 0 计入合计）
    missing = [i["code"] for i in items if not i["subs"]]
    out_items, A, A1, A1_adj, A2 = [], D(0), D(0), D(0), D(0)
    for it in items:
        if not it["subs"]:
            out_items.append(dict(it, subs=[], unit_price=None, amount=None))
            continue
        amount = D(0)
        subs = []
        for quota, content, cvs in it["subs"]:
            _cons_before = None
            _demo_cvs = [c for c in (cvs or []) if c in engine.CONVERSIONS]
            cons, traces, checks, direct = engine.apply_conversions(quota, _demo_cvs, regime)
            if checks.get("定额存在") == "MISS":
                # 内置样例库只有 11 个 DE 码；真实工程导入的定额码回落真实库（sjms_quota.quota，只读）。
                # 只做取价适配，综合单价仍由 engine.unit_price 计算，管理费/利润口径不复制。
                q_cons, q_checks = quota_lib.consumption(quota)
                if q_cons is None:
                    unmatched.append({"清单": it["code"], "子目": quota})
                    continue
                cons, checks = q_cons, q_checks
                traces = [{"换算ID": "-", "源": "sjms_quota.quota", "类型": "真实定额库·基价法取价",
                           "对象": quota, "定额名称": q_checks.get("定额名称"),
                           "定额单位": q_checks.get("定额单位"),
                           "规则": "基价=人工+材料+机械，按单位系数归一后由 unit_price 计取管理费/利润",
                           "来源": "out\\sjms_quota.sqlite", "校验": "三行拆分合计=基价"}]
                _cv_rows = _rule_convs(con, it.get("id"), quota)
                _cons_before = [dict(c) for c in cons]      # 换算前快照（费用项拆分用）
                _tr, _n_applied = _apply_rule_convs(cons, _cv_rows)
                traces.extend(_tr)
                if _cv_rows and not _n_applied:
                    traces.append({"换算ID": "-", "源": "conversion_instance",
                                   "类型": "换算未生效", "对象": quota,
                                   "校验": "目标费用项不在该定额内，换算不适用（单价按原值）"})
            up = engine.unit_price(cons, regime)
            sub_qty = money(D(it["qty"]) * D(content))
            sub_amount = money(up["金额"] * sub_qty)
            amount += sub_amount
            A1 += money(up["人工费"] * sub_qty)
            A1_adj += money(up["人工费调整"] * sub_qty)
            A2 += money(up["机械费"] * sub_qty)
            _up0 = engine.unit_price(_cons_before, regime) if _cons_before is not None else up
            _keys = (("人工", "人工费"), ("材料", "材料费"), ("机械", "机械费"),
                     ("管理费", "管理费"), ("利润", "利润"), ("附加税", "附加税"))
            _split = {k: {"before": str(_up0.get(kk, D(0))), "after": str(up.get(kk, D(0))),
                          "delta": str(money(up.get(kk, D(0)) - _up0.get(kk, D(0))))}
                      for k, kk in _keys}
            subs.append({"quota": quota, "content": str(content), "cvs": cvs,
                         "unit_price": str(up["金额"]), "amount": str(sub_amount),
                         "cost_split": _split,
                         "cost_split_sum_delta": str(money(sum(
                             (up.get(kk, D(0)) - _up0.get(kk, D(0)) for _k, kk in _keys), D(0)))),
                         "consumption": [{"kind": c["kind"], "name": c["name"],
                                          "qty": str(c["qty"]), "price": str(c["price"])}
                                         for c in cons],
                         "traces": traces})
        if not subs:
            # 该清单项挂的子目全部定额码不在库 → 不给 0 单价，回到「未组价」
            missing.append(it["code"])
            out_items.append(dict(it, subs=[], unit_price=None, amount=None))
            continue
        up_total = money(amount / D(it["qty"]))
        amt = money(up_total * D(it["qty"]))
        A += amt
        out_items.append(dict(it, subs=subs, unit_price=str(up_total), amount=str(amt)))
    A, A1, A2 = money(A), money(A1), money(A2)
    # O（其他项目费）/ B（单价措施费）只从库内取；无源即 0 并标「无源」。
    # 禁止回落 calc_boq_poc.OTHER_ITEMS / MEASURE_2013 的演示常量（2026-11-16 P0）。
    # 组规（2026-11-10 定，2026-11-16 复核）：汇总金额一律取 project_summary 汇总行，
    # 明细表只判「能否复算」，不得替代汇总金额。界面实测 measure_item Σ=186,875.77，
    # 与汇总差 71,054.12（恰为安全文明施工措施费）→ 明细重复计入，故不用明细。
    tabs = _tables(con)

    def _summary_row(*needles):
        if "project_summary" not in tabs:
            return None, "/".join(needles)
        for r in con.execute("select label,amount from project_summary order by id"):
            lab = str(r["label"] or "")
            if all(n in lab for n in needles) and r["amount"] is not None:
                return D(str(r["amount"])), lab
        return None, "/".join(needles)

    _m, _msrc, _msect = _summary_map(con)
    o_val, o_lab = _m.get("O"), _msrc.get("O", "其他项目清单计价合计")
    b_val, b_lab = _m.get("B"), _msrc.get("B", "单价措施项目清单计价合计")
    b1_val, b1_lab = _m.get("B1"), _msrc.get("B1", "单价措施段·其中：定额人工费")
    O = money(o_val if o_val is not None else D(0))
    B = money(b_val if b_val is not None else D(0))
    # sources 只装语义（有源/无源）；B1 的**数值**走独立参数，不许再塞进 sources
    # （2026-11-16：上一版把 "单价措施人工额": "0" 塞进 sources，导致 B1 恒为 0、
    #   且缺源检测永远不触发，58,919.68 因此被低估）。
    sources = {"其他项目": "有源" if o_val is not None else "无源",
               "单价措施": "有源" if b_val is not None else "无源",
               "单价措施人工": "有源" if b1_val is not None else "无源"}
    other_rows = [(o_lab, str(o_val))] if o_val is not None else []
    res = engine.summarize(regime, A, A1, A1_adj, A2, O=O, B=B,
                           other=other_rows, sources=sources,
                           B1=b1_val if b1_val is not None else None)
    calc_status = "试算（口径未参与判定）"      # status 不承担口径结论
    status = calc_status
    has_priced = any(it["subs"] for it in out_items)
    return {"items": out_items, "missing": missing, "has_priced": has_priced,
            "unmatched_quota": unmatched,
            "O": _s(res.get("O")), "B": _s(res.get("B")),
            "O_行": o_lab if o_val is not None else None,
            "B_行": b_lab if b_val is not None else None,
            "B1": _s(b1_val),
            "B1_行": b1_lab if b1_val is not None else None,
            "汇总段归属": _msect,
            "缺源": res.get("缺源") or [], "rows_sum": res.get("rows_sum"),
            "sources": sources, "明细": res.get("明细"),
            "A": _s(A), "A1": _s(A1),
            "A1_adj": _s(A1_adj), "A2": _s(A2),
            "rows": [list(r) for r in res["rows"]],
            "total": _s(res.get("total")),
            "status": status}


def compute_direct(con):
    """入口 B「直价计费」只读计算（2026-11-10 第二版，Chief 契约）。

    金额五个组成部分一律取表-04 汇总行（project_summary）：分部分项／措施项目合计／
    其他项目／规费／税金；明细表（boq_item／measure_item／fee_item）只用于「能否复算」判定。
    汇总行缺失、或汇总有金额而明细整表/整行缺失 → 拒出（direct_fee 先阻断）。
    源表总造价（表-04 工程总造价）只用于对账/混口径检测，不并入引擎重算值。
    """
    items, skipped = [], []
    for r in con.execute("select code,name,unit,qty,ref_price,ref_amount from boq_item order by id"):
        price = r["ref_price"] if r["ref_price"] is not None else r["price"] if "price" in r.keys() else None
        amt = r["ref_amount"]
        if amt is None and price is not None and r["qty"] is not None:
            amt = D(price) * D(r["qty"])
        if amt is None:
            # 源表量/单价/合价有缺口：显式跳过并记录，不得当 0 计入
            skipped.append({"code": r["code"], "name": r["name"],
                            "reason": "源表量为空或单价/合价无值"})
            continue
        amt = D(amt)
        items.append({"code": r["code"], "name": r["name"], "unit": r["unit"],
                      "qty": str(r["qty"] or 0), "unit_price": str(D(price or 0)),
                      "amount": str(amt)})
    if not items:
        print("ERROR 无清单明细/清单价（先 import-boq-xlsx）", file=sys.stderr)
        raise SystemExit(2)
    # ---- 表-04 汇总层取数 + 明细层复算资格（唯一实现 tools/engine/direct_source.py）----
    f_src = direct_source.facts(con, D)
    ev = direct_source.evaluate(f_src, D, money)
    A, M, O, I, K = ev["A"], ev["M"], ev["O"], ev["I"], ev["K"]
    total = ev["total"]                    # 下浮后（有登记时）；无登记 = 下浮前
    total_before = ev["下浮前总造价"]       # 税基×1.09
    discount = ev["下浮"]
    dflags = ev["下浮flags"]
    ref_total = ev["source_total"]
    diff = (ref_total - total) if ref_total is not None else None
    lack_src = ev["lack"]
    src_state = ev["src_state"]
    notes = ev["明细差异"]
    tax_base, tax_rate = ev["tax_base"], ev["tax_rate"]
    tax_base_src, tax_rate_src = ev["tax_base_src"], ev["tax_rate_src"]
    gf = f_src["gf"]
    # 检测要素：表-04 工程总造价 + 表-13 税金基数
    detect_ok = ref_total is not None and tax_base_src is not None
    if lack_src:
        total_status = "待核实（缺源即拒出：%s）" % "；".join(lack_src)
    elif notes:
        total_status = "待核实（汇总与明细不一致：%s）" % "；".join(notes)
    elif (discount or {}).get("系数"):
        if discount.get("已解释"):
            total_status = "待核实（下浮后金额＝表-04；下浮系数 %s 依据待核实）" % discount["系数"]
        else:
            total_status = "待核实（下浮后金额与表-04 不符：差 %s）" % discount.get("源表差_下浮后")
    elif "DISCOUNT_UNEXPLAINED" in dflags:
        total_status = ("待核实（DISCOUNT_UNEXPLAINED：表-04 比下浮前少 %s，未登记下浮系数）"
                        % money(total_before - (ref_total or D(0))))
    elif ref_total is not None and abs(ref_total - total) <= D("0.02"):
        total_status = "可用"
    else:
        total_status = "待核实（总造价与重算不符）"
    source_total_status = total_status

    # ---- 复算来源标注（V2 硬规矩）：computed=基数×费率复算；copied_from_source=照抄汇总行；
    #      not_recomputable=缺证。不许把照抄写成复算。
    def classify(base, rate, amount):
        if amount is None:
            return "not_recomputable", "无源金额"
        if base is not None and rate is not None:
            calc = D(base) * D(rate) / 100
            if abs(D(calc) - D(amount)) <= D("0.01"):
                return "computed", "基数 %s × 费率 %s%% = %s" % (D(base), D(rate), money(calc))
            return "not_recomputable", "基数×费率=%s 与源金额 %s 不符" % (money(calc), D(amount))
        return "copied_from_source", "源表无计算基础/费率，照抄汇总金额"

    def fee_row(code, name, amount, base=None, rate=None, extra=None):
        src, why = classify(base, rate, amount)
        return {"费用代号": code, "名称": name, "金额": str(money(amount)),
                "计算基础": str(base) if base is not None else None,
                "费率": str(rate) if rate is not None else None,
                "source": src, "依据": why, "备注": extra}

    rows = [
        fee_row("一", "分部分项工程费", A, None, None, "照抄表-04 汇总行（分部分项工程量清单计价合计）"),
        fee_row("三", "措施项目费", M, None, None, "照抄表-04 汇总行（措施项目合计）"),
        fee_row("四", "其他项目费", O, None, None, "照抄表-04 汇总行（其他项目清单计价合计，源行为空→0）"),
        fee_row("五", "规费", I,
                gf["base"] if gf is not None else None,
                gf["rate"] if gf is not None else None,
                "照抄表-04 汇总行（规费）；表-13 明细行"),
        {"费用代号": "六", "名称": "税金", "金额": str(money(K)),
         "计算基础": str(tax_base_src) if ev["tax_computed"] else None,
         "费率": str(tax_rate_src) if ev["tax_computed"] else None,
         "source": "computed" if ev["tax_computed"] else "copied_from_source",
         "依据": ("基数 %s × 费率 %s%% = %s（表-04 税金行）"
                  % (tax_base_src, tax_rate_src, money(K))) if ev["tax_computed"]
         else "表-04 税金行；明细无基数/费率或与税基不符，照抄",
         "备注": "税基=一+三+四+五=%s" % money(tax_base)},
        {"费用代号": "七", "名称": "工程总造价", "金额": str(money(total)),
         "计算基础": None, "费率": None, "source": "computed",
         "依据": "= 一＋三＋四＋五＋六 相加"
                 + ("；再下浮 %s" % discount["系数"] if (discount or {}).get("系数") else ""),
         "备注": ("下浮前 %s × %s = %s（下浮系数依据待核实）"
                  % (money(total_before), discount["系数"], money(total)))
                 if (discount or {}).get("系数") else None},
    ]
    # 分部分项：单价照抄源表，只做「量×单价=合价」逐条校验 → 仍标 copied（不许写成复算）
    bad = con.execute("select count(*) from boq_item where ref_price is not null and qty is not null"
                      " and ref_amount is not null"
                      " and abs(round(qty*ref_price,2)-ref_amount)>0.02").fetchone()[0]
    rows[0]["备注"] = "照抄表-04；明细量×单价=合价 校验：%s" % (
        "0 条不符" if not bad else "%d 条不符" % bad)
    if bad:
        rows[0]["依据"] = "明细量×单价与合价不符 %d 条，明细不可复算" % bad

    lack = [r for r in rows if r["source"] != "computed"]
    computed_amt = sum((D(r["金额"]) for r in rows[:-1] if r["source"] == "computed"), D(0))
    payload = {"mode": "direct", "items": items, "rows": rows,
               "A": str(A), "M": str(M), "O": str(O), "I": str(I), "K": str(K),
               "total": None if lack_src else str(total),
               "下浮前总造价": str(money(total_before)),
               "下浮率": (discount or {}).get("系数"),
               "下浮后总造价": str(money(total)) if (discount or {}).get("系数") else None,
               "下浮额": (discount or {}).get("下浮额"),
               "下浮": discount, "下浮flags": dflags,
               "税基": str(tax_base), "税率": str(tax_rate),
               "源表总造价": str(ref_total) if ref_total is not None else None,
               "源表差": str(diff) if diff is not None else None,
               "下浮前源表差": (str(ref_total - total_before)
                          if ref_total is not None else None),
               "缺证清单": lack, "混口径检测": None,
               "缺源清单": lack_src, "组成项有源": src_state,
               "汇总行": ev["汇总行"], "明细差异": notes,
               "未计入清单": skipped,
               "税基互证": {"源税基": str(tax_base_src) if tax_base_src is not None else None,
                         "组成项和": str(money(A + M + O + I)),
                         "一致": bool(ev["tax_computed"] or tax_base_src is None)},
               "检测要素齐全": detect_ok,
               "总造价状态": total_status,
               "源表总造价状态": source_total_status,
               "复算口径": {"computed_rows": len(rows) - len(lack), "total_rows": len(rows),
                         "computed_amount": str(money(computed_amt)),
                         "computed_pct": (round(float(computed_amt / total_before * 100), 2)
                                          if total_before else 0.0),
                         "note": "computed=基数×费率复算；copied_from_source=照抄表-04 汇总行；not_recomputable=缺证；占比按下浮前总造价"},
               "status": ("可用" if detect_ok and not lack_src and not notes
                          and not (discount or {}).get("系数") and not dflags
                          else "待核实")}
    return payload


def direct_fee(con, out_dir):
    """入口 B 写库包装：compute_direct → fee_result + out/direct_fee.json + 打印。"""
    payload = compute_direct(con)
    if payload.get("缺源清单"):
        # 缺源即拒出：A/M/O/I/税金 任一无源 → 不得当 0 算税基、不得出总造价
        print("FEE_RESULT=TOTAL_UNVERIFIED 缺源即拒出：" + "；".join(payload["缺源清单"]))
        print("  不写 fee_result、不产 direct_fee.json、不出总造价结论")
        return 1
    if not payload["检测要素齐全"]:
        # 缺检测要素 → 不许出「总造价」结论，也不落 fee_result
        print("FEE_RESULT=TOTAL_UNVERIFIED 缺检测要素（表-04 总造价 / 表-13 税金基数），"
              "不出总造价结论：%s" % payload["总造价状态"])
        return 1
    total = D(payload["total"])
    con.execute("insert into fee_result(regime,payload,total,created_at,last_log_id)"
                " values(?,?,?,datetime('now'),?)",
                ("direct", json.dumps(payload, ensure_ascii=False), float(total),
                 _last_log_id(con)))
    con.commit()
    out_dir = os.path.join(out_dir, "out")
    os.makedirs(out_dir, exist_ok=True)
    try:
        with open(os.path.join(out_dir, "direct_fee.json"), "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=1)
    except Exception:
        pass
    print("OK fee mode=direct items=%d A=%s M=%s O=%s I=%s K=%s total=%s"
          % (len(payload["items"]), payload["A"], payload["M"], payload["O"],
             payload["I"], payload["K"], payload["total"]))
    print("  税基=%s 税率=%s" % (payload["税基"], payload["税率"]))
    d = payload.get("下浮") or {}
    if d.get("系数"):
        print("  DISCOUNT_APPLIED(%s) 下浮前=%s 下浮额=%s 下浮后=%s 源表差_下浮后=%s"
              % (d["系数"], payload["下浮前总造价"], d.get("下浮额"),
                 payload["下浮后总造价"], d.get("源表差_下浮后")))
        print("  DISCOUNT_BASIS_UNVERIFIED 下浮系数合同/招标依据未取得 → 依据待核实"
              "（登记：out\\real\\下浮率登记.json id=%s）" % d.get("登记id"))
    elif "DISCOUNT_UNEXPLAINED" in (payload.get("下浮flags") or []):
        print("  DISCOUNT_UNEXPLAINED 表-04 比下浮前少 %s，未登记下浮系数 → 待核实（不得定性为计算错误）"
              % money(D(payload["下浮前总造价"]) - D(payload["源表总造价"] or 0)))
    sh = payload.get("汇总行") or {}
    print("  表-04 汇总行：分部分项=%s｜措施=%s｜其他=%s｜规费=%s｜税金=%s｜总造价=%s"
          % (sh.get("分部分项"), sh.get("措施"), sh.get("其他项目"),
             sh.get("规费"), sh.get("税金"), sh.get("工程总造价")))
    if payload.get("明细差异"):
        print("  WARN 汇总与明细不一致（只标待核实，不代改源值）：%s"
              % "；".join(payload["明细差异"]))
    if payload.get("未计入清单"):
        print("  WARN 未计入清单 %d 条（源表量/价有缺口，不得当 0）：%s"
              % (len(payload["未计入清单"]),
                 "；".join("%s %s(%s)" % (x["code"], x["name"], x["reason"])
                          for x in payload["未计入清单"])))
    for r in payload["rows"]:
        print("  %-4s %-12s %14s  source=%s" % (
            r["费用代号"], r["名称"], r["金额"], r["source"]))
    kp = payload["复算口径"]
    lack = payload["缺证清单"]
    print("  复算口径：%d/%d 行 computed，金额 %s / 下浮前 %s = %.2f%%"
          % (kp["computed_rows"], kp["total_rows"], kp["computed_amount"],
             payload["下浮前总造价"], kp["computed_pct"]))
    if lack:
        print("  缺证清单（source≠computed，%d 项）：%s" % (
            len(lack), "；".join("%s(%s)" % (r["名称"], r["source"]) for r in lack)))
    if payload["源表总造价"] is not None:
        print("  SOURCE_总造价=%s 下浮后差=%s 下浮前差=%s"
              % (payload["源表总造价"], payload["源表差"], payload["下浮前源表差"]))
    print("  TOTAL_STATUS=%s" % payload["总造价状态"])
    print("  组成项有源=%s" % "，".join(
        "%s:%s" % (k, "有源" if v["有源"] else "无源")
        for k, v in payload["组成项有源"].items()))
    zj = payload["税基互证"]
    if zj["一致"]:
        print("  税基互证=一致（源税基 %s＝组成项和 %s）" % (zj["源税基"], zj["组成项和"]))
    else:
        print("  税基互证=不一致（源税基 %s ≠ 组成项和 %s，标待核实不代改）"
              % (zj["源税基"], zj["组成项和"]))
    if payload.get("源表总造价") is not None:
        print("  源表总造价 %s → %s" % (payload["源表总造价"], payload["源表总造价状态"]))
    return 0


def _caliber_table(con, regime):
    """口径判定表：合同 → 招标/签约日期 → ClassificationID，逐级取第一个有证据的。

    返回 (表, 是否判定成立)。**无证据即「未登记」，不得拿 --regime 的默认值当结论**。
    """
    proj = con.execute("select * from project limit 1").fetchone()
    keys = proj.keys() if proj is not None else []

    def _v(k):
        return (proj[k] if (proj is not None and k in keys and proj[k] not in (None, "")) else "")

    rows, hit = [], None
    for lvl, name in ((1, "合同约定"), (2, "招标/签约日期"), (3, "ClassificationID")):
        if lvl == 1:
            ev = _v("caliber_contract") or _v("contract_no")
        elif lvl == 2:
            ev = _v("caliber_bid_date") or _v("bid_date") or _v("sign_date")
        else:
            ev = _v("classification_id")
        rows.append({"级别": lvl, "依据": name,
                     "证据": ev or "未登记（工程库内无该字段值）",
                     "结论": ev or "未登记"})
        if ev and hit is None:
            hit = lvl
    rows.append({"级别": "旁证", "依据": "源件元数据",
                 "证据": "原 GBQ4 样本 Config.ini: Region=江西 / ClassificationID=JiangXi2004 / 模板=清单计价（数据侧实测）",
                 "结论": "导出件 .xls 不含该元数据，只能作旁证，不能作为判定依据"})
    rows.append({"级别": "本次试算", "依据": "--regime 入参",
                 "证据": regime, "结论": "人工声明，非判定"})
    rows.append({"级别": "结论", "依据": "三级判定",
                 "证据": "" if hit else "三级均无登记值",
                 "结论": ("口径已判定（第 %d 级）" % hit) if hit else "口径待核实"})
    return rows, bool(hit)


def _load_total_gate():
    """加载 tools/qa/total_gate.py（防编造总造价门禁，测试侧维护，直接复用不复制）。"""
    spec = importlib.util.spec_from_file_location(
        "total_gate", os.path.join(WS, "tools", "qa", "total_gate.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def composed_fee_2017(con, proj_dir: str) -> int:
    """2017 口径组价试算（jx-2013-2017）：基价法，措施/规费/税金按 2017 费用定额。

    数据源是 std17_item_v2 的 OCR 条目，结果一律待核实，不得当作官方统一基价或审定。
    与 2013 口径的区别：2013 的基数要求「单价措施人工费 B1」，本口径以定额人工费为基数，
    因此纯分部分项工程也能出总造价；出数前仍要过恒等式（总造价 − Σ组成 = 0）。
    """
    import sys as _sys
    _ws = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if _ws not in _sys.path:
        _sys.path.insert(0, _ws)
    from tools.engine.pricing import price_std17_project
    from tools.model.project import BillItem, Project, QuotaItem, Section, Unit

    items = con.execute("select id, code, name, unit, qty, feature from boq_item order by id").fetchall()
    subs = {}
    for r in con.execute("select item_id, quota_code from boq_subitem order by id"):
        subs.setdefault(r["item_id"], []).append(r["quota_code"])
    bills = []
    for r in items:
        bill = BillItem(code=r["code"], name=r["name"] or "", feature=r["feature"] or "",
                        unit=r["unit"] or "", qty=D(r["qty"] or 0),
                        price=D(0), amount=D(0))
        for code in subs.get(r["id"], []):
            bill.quotas.append(QuotaItem(no=code, name="", unit=r["unit"] or "",
                                         qty=D(r["qty"] or 0), price=D(0), amount=D(0)))
        bills.append(bill)
    if not any(b.quotas for b in bills):
        print("FEE_RESULT=SKIP 全部清单未组价，不出总造价（2017 口径）")
        return 2
    project = Project(name=os.path.basename(proj_dir.rstrip("\\/")),
                      units=[Unit(name="单位工程", sections=[Section(name="分部分项", bills=bills)])])
    price = price_std17_project(project, "建筑工程")
    unpriced = sum(1 for b in bills if not b.quotas)
    if price.missing:
        print("WARN 2017 定额缺号（不计价、不当 0）：%s"
              % ";".join("%s→%s" % (c, q) for c, q, _ in price.missing[:10]))
    if unpriced:
        print("WARN 未组价清单（跳过，不猜）：%d 条" % unpriced)
    fee = price.fee
    for seq, label, key in (("一", "分部分项工程费", "分部分项"), ("二", "措施项目费", "措施"),
                            ("三", "其他项目费", "其他"), ("四", "规费", "规费"),
                            ("五", "税金", "税金"), ("六", "工程总造价", "总造价")):
        print("  %-3s %-16s %s" % (seq, label, fee.get(key)))
    if price.check() != D("0.00") or fee.get("分部分项", D(0)) <= 0:
        print("FEE_RESULT=FAIL 恒等式未闭合：%s" % price.check(), file=sys.stderr)
        return 1
    payload = {"regime": "2017", "bills": price.bills, "unpriced": unpriced,
               "fee": {k: str(v) for k, v in fee.items()},
               "missing": [list(m) for m in price.missing],
               "系统": "jx-2013-2017", "口径": "std17_item_v2 OCR 试算（待核实，非官方统一基价）",
               "status": price.status,
               "mode": "composed", "rows": [], "items": []}
    payload["rows"] = [["一", "分部分项工程费", str(fee["分部分项"])],
                       ["二", "措施项目费", str(fee["措施"])],
                       ["三", "其他项目费", str(fee["其他"])],
                       ["四", "规费", str(fee["规费"])],
                       ["五", "税金", str(fee["税金"])],
                       ["六", "工程总造价", str(fee["总造价"])]]
    from tools.engine import quota_lib as _ql
    for b in bills:
        if not b.quotas:
            continue
        amount = D(0)
        for q in b.quotas:
            info = _ql.lookup(q.no)
            if info:
                amount += D(info["base"]) / D(info["unit_factor"] or 1) * b.qty
        unit_price = (amount / b.qty) if b.qty else D(0)
        payload["items"].append({"code": b.code, "name": b.name, "unit": b.unit,
                                 "qty": str(b.qty),
                                 "unit_price": str(unit_price.quantize(D("0.01"))),
                                 "amount": str(amount.quantize(D("0.01")))})
    con.execute("insert into fee_result(regime,payload,total,created_at,last_log_id)"
                " values(?,?,?,datetime('now'),?)",
                ("2017", json.dumps(payload, ensure_ascii=False, default=str),
                 str(fee["总造价"]), _last_log_id(con)))
    con.commit()
    print("OK fee regime=2017 status=待核实 total=%s（OCR 试算，非官方统一基价；Σ组成行=%s，恒等式 0.00）" % (fee["总造价"], fee["总造价"]))
    return 0


def _load_bills_2017(con):
    """project.db → [(code, name, unit, qty, [quota codes])]，按 id 排序。"""
    items = con.execute("select id, code, name, unit, qty from boq_item order by id").fetchall()
    subs = {}
    for r in con.execute("select item_id, quota_code from boq_subitem order by id"):
        subs.setdefault(r["item_id"], []).append(r["quota_code"])
    return [(r["code"], r["name"] or "", r["unit"] or "", D(r["qty"] or 0), subs.get(r["id"], []))
            for r in items]


def _bill_amount_2017(bills):
    """按 2017 基价法算每清单合价：Σ(基价/单位系数×数量)，返回 {code: amount}。"""
    from tools.engine import quota_lib as _ql
    out = {}
    for code, _name, _unit, qty, qcodes in bills:
        amount = D(0)
        for q in qcodes:
            info = _ql.lookup(q)
            if info:
                amount += D(info["base"]) / D(info["unit_factor"] or 1) * qty
        out[code] = amount.quantize(D("0.01"))
    return out


def cmd_audit_2017(a):
    """2017 口径送审/审定审减对比：同一套基价法算两版，差额定案。

    判据：Σ(送审−审定) == 送审合计 − 审定合计（差 ≤0.01），否则不出结论。
    """
    import sys as _sys
    _ws = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if _ws not in _sys.path:
        _sys.path.insert(0, _ws)
    con1 = _db(a.send)
    con2 = _db(a.audit)
    send = _bill_amount_2017(_load_bills_2017(con1))
    audit = _bill_amount_2017(_load_bills_2017(con2))
    con1.close()
    con2.close()
    codes = sorted(set(send) | set(audit))
    rows = []
    for code in codes:
        s = send.get(code, D(0))
        t = audit.get(code, D(0))
        rows.append((code, s, t, s - t))
    sum_send = sum(send.values(), D(0))
    sum_audit = sum(audit.values(), D(0))
    diff_sum = sum(r[3] for r in rows)
    ok = abs(diff_sum - (sum_send - sum_audit)) <= D("0.01")
    print("2017 审减对比：清单 %d 条｜送审 %s｜审定 %s｜审减 %s"
          % (len(rows), sum_send, sum_audit, -diff_sum))
    for code, s, t, d in rows[: a.limit]:
        if d == 0:
            continue
        print("  %-14s 送审 %12s 审定 %12s 审减 %12s" % (code, s, t, d))
    print("CHECK_SUM=%s（Σ逐条 = 送审合计−审定合计）" % ("PASS" if ok else "FAIL"))
    # 出件：审减对比表 xlsx（有差异的行 + 合计行），落到审定工程 out/ 下
    try:
        import openpyxl
        out_dir = os.path.join(a.audit, "out")
        os.makedirs(out_dir, exist_ok=True)
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "2017审减对比"
        ws.append(["清单编码", "送审合价", "审定合价", "审减额"])
        for code, s, t, d in rows:
            if d == 0:
                continue
            ws.append([code, float(s), float(t), float(d)])
        ws.append(["合计", float(sum_send), float(sum_audit), float(diff_sum)])
        out_xlsx = os.path.join(out_dir, "审减对比_2017.xlsx")
        wb.save(out_xlsx)
        print("AUDIT_XLSX=%s" % out_xlsx)
    except Exception as exc:  # 出件失败不影响结论，但要说清楚
        print("WARN 审减对比表写盘失败：%s" % exc)
    if a.json:
        print(json.dumps([{"code": c, "send": str(s), "audit": str(t), "diff": str(d)}
                          for c, s, t, d in rows], ensure_ascii=False))
    return 0 if ok else 1


def cmd_suggest_quota(a):
    """参考库套定额建议：清单(编码/名称/特征) → 历史同码同特征的定额子目 Top-k。

    只读 out/sjms_quota.sqlite；只给建议与出处，不写工程库。
    """
    import sqlite3 as _sq
    import sys as _sys
    _ws = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if _ws not in _sys.path:
        _sys.path.insert(0, _ws)
    from tools.engine.quota_match import _bigram_jaccard as _J

    db = os.path.join(_ws, "out", "sjms_quota.sqlite")
    con = _sq.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = _sq.Row
    try:
        # 优先用扩展库（851 对 / 513 条清单 / 148 条多套法），退回 213 条金样本
        has_all = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='bill_quota_ref_all'"
        ).fetchone()
        src_tbl = "bill_quota_ref_all" if has_all else "bill_quota_ref"
        rows = con.execute(
            f"SELECT 清单编码, 项目特征, 定额编号, 定额名称, 含量, 来源文件 FROM {src_tbl}"
        ).fetchall()
        if not rows:
            print("参考库为空（bill_quota_ref）")
            return 2
        code9 = "".join(ch for ch in str(a.code or "") if ch.isdigit())[:9]
        scored = []
        for r in rows:
            rcode = "".join(ch for ch in str(r["清单编码"]) if ch.isdigit())[:9]
            same = 1.0 if (code9 and rcode == code9) else 0.0
            sim = _J(a.feature or "", r["项目特征"] or "")
            sim = max(sim, 0.6 * _J(a.name or "", r["定额名称"] or ""))
            score = same * 1.0 + sim
            if score <= 0:
                continue
            scored.append((score, r))
        scored.sort(key=lambda x: -x[0])
        seen, out = set(), []
        for score, r in scored:
            key = (r["定额编号"], r["项目特征"])
            if key in seen:
                continue
            seen.add(key)
            out.append((score, r))
            if len(out) >= a.limit:
                break
        if not out:
            print("NO_SUGGEST：参考库里没有同编码或特征相近的记录")
            return 1
        # 多套法：同清单编码在历史书里出现过的「子目组合」，按出现次数排序
        # 折算含量不在 (0.01, 10] 的多为书里单位/口径异常，不进“历史套法”
        def _norm_ok(row):
            keys = row.keys() if hasattr(row, "keys") else []
            try:
                qty = float(row["含量"] or 0)
            except Exception:
                qty = 0.0
            if "折算含量" not in keys or row["折算含量"] is None:
                return 0.0001 <= qty <= 10      # 没有系数时用原始含量兜底判定
            v = float(row["折算含量"])
            return 0.01 <= v <= 10

        same = [r for r in rows
                if "".join(ch for ch in str(r["清单编码"]) if ch.isdigit())[:9] == code9
                and _norm_ok(r)]
        if same:
            plans: dict[tuple, list] = {}
            for r in same:
                key = (r["来源文件"], r["定额编号"])
                plans.setdefault(key, []).append(r["含量"])
            print("同码历史套法（%d 条记录 / %d 种组合）：" % (len(same), len(plans)))
            for (src, quota), qtys in list(plans.items())[:8]:
                print("  %-8s 含量 %-8s 出处 %s" % (quota, qtys[0], (src or "")[:26]))

        print("套定额建议（参考库 %d 条，Top%d）：" % (len(rows), len(out)))
        for i, (score, r) in enumerate(out, 1):
            print("  %d) %-8s %-24s 含量 %-8s 匹配 %.2f  出处 %s"
                  % (i, r["定额编号"], (r["定额名称"] or "")[:24], r["含量"], score,
                     (r["来源文件"] or "")[:24]))
        return 0
    finally:
        con.close()


def cmd_boq_check(a):
    """清单体检：五要素 + 量价交叉（规则源自 costing-master boq-check-rules，MIT）。"""
    import sys as _sys
    _ws = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if _ws not in _sys.path:
        _sys.path.insert(0, _ws)
    from tools.engine.boq_check import check_db
    con = _db(a.dir)
    rep = check_db(con)
    con.close()
    print("清单体检：清单 %d 条，问题 %d 条" % (rep.total, len(rep.findings)))
    for rule, n in sorted(rep.by_rule().items(), key=lambda x: -x[1]):
        print("  %-18s %d" % (rule, n))
    for f in rep.findings[: a.limit]:
        print("  [%s] %-16s %-14s %s%s"
              % (f.level, f.rule, f.code or "-", f.message,
                 ("（依据：%s）" % f.evidence) if f.evidence else ""))
    return 0 if not rep.findings else 1


def cmd_export_pack(a):
    """一键导出包：清单 + 组价方案 + 体检（与界面同源，无需二次勾选）。"""
    import sys as _sys
    _ws = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if _ws not in _sys.path:
        _sys.path.insert(0, _ws)
    from tools.engine.export_pack import export_pack
    sheets = tuple(x.strip() for x in (a.sheets or "清单,组价方案,体检,取费依据").split(",") if x.strip())
    out = export_pack(a.dir, a.out or None, sheets=sheets, profession=a.profession)
    print("EXPORT_PACK=" + out)
    return 0


def cmd_attach_quota(a):
    """写入子目（同定额重复执行视为覆盖，与 Web 行为一致）。"""
    db = os.path.join(a.dir, "project.db")
    con = sqlite3.connect(db)
    try:
        row = con.execute("SELECT id FROM boq_item WHERE code=?", (a.code,)).fetchone()
        if not row:
            print("清单不存在：%s" % a.code)
            return 2
        con.execute("DELETE FROM boq_subitem WHERE item_id=? AND quota_code=?", (row[0], a.quota))
        con.execute("INSERT INTO boq_subitem(item_id, quota_code, content) VALUES (?,?,?)",
                    (row[0], a.quota, a.content))
        con.commit()
        n = con.execute("SELECT COUNT(*) FROM boq_subitem WHERE item_id=?", (row[0],)).fetchone()[0]
    finally:
        con.close()
    print("已写入 %s → %s（含量 %s），该清单现有 %d 个子目" % (a.code, a.quota, a.content, n))
    return 0


def cmd_ocr_stats(a):
    """打印 quota_book_ocr 的构成：书 / 册 / 条目数 / 名称完整度。"""
    import sqlite3
    db = os.path.join(WS, "out", "sjms_quota.sqlite")
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = con.execute("SELECT 书, COUNT(*), SUM(CASE WHEN length(名称)>=6 THEN 1 ELSE 0 END) "
                       "FROM quota_book_ocr GROUP BY 书 ORDER BY 2 DESC").fetchall()
    print("书           条目    名称≥6字")
    for book, n, good in rows:
        print("%-10s %7d %8d" % (book, n, good or 0))
    vols = con.execute("SELECT 书, 册, COUNT(*) FROM quota_book_ocr GROUP BY 书, 册 "
                       "ORDER BY 书, 2").fetchall()
    print("\n按册：" + "；".join("%s-%s册 %d" % (b, v, n) for b, v, n in vols))
    con.close()
    return 0


def cmd_plan_suggest(a):
    """定额推荐：清单 → 同专业定额候选（不写入工程，仅供人确认）。"""
    if WS not in sys.path:
        sys.path.insert(0, WS)
    from tools.engine.quota_suggest import suggest
    rows = suggest(a.code, a.name, a.feature, k=a.k, unit_hint=a.unit, edition=a.edition)
    if not rows:
        print("无可推荐候选（该专业定额名称在库内不可读或库缺失）")
        return 2
    print("清单 %s %s → 推荐 %d 条（推荐·待确认，不得直接作为审定依据）"
          % (a.code, a.name, len(rows)))
    for r in rows:
        print("  %-10s %-26s 单位 %-6s 基价 %9.2f 匹配度 %5.1f  %s" %
              (r.quota, r.name[:24], r.unit, r.base, r.score, getattr(r, "src", "")))
    return 0


def cmd_plan_gap(a):
    """调用 engine/plan_gap.py 生成缺口清单。"""
    import runpy
    runpy.run_path(os.path.join(WS, "tools", "engine", "plan_gap.py"), run_name="__main__")
    return 0


def cmd_fee_trace(a):
    """取费追溯：把总造价拆到「基数 × 费率 = 金额」，每层标依据。"""
    import sys as _sys
    _ws = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if _ws not in _sys.path:
        _sys.path.insert(0, _ws)
    from tools.engine import fee_program
    from tools.engine.pricing import price_std17_project
    from tools.engine.proj2017_report import load_project

    project = load_project(os.path.join(a.dir, "project.db"))
    price = price_std17_project(project, a.profession)
    fee = price.fee
    rates = fee_program.load_rates_2017(a.profession)
    parts = getattr(price, "parts", {}) or {}
    labor = parts.get("定额人工费", D(0))
    lab_mech = parts.get("定额人工机械费", D(0))
    cs_rate = sum((rates.get(k, D(0)) for k in ("安全文明环保费", "临时设施费", "其他总价措施费")), D(0))
    gf_rate = sum((rates.get(k, D(0)) for k in ("社会保险费", "住房公积金", "工程排污费")), D(0))
    tax_rate = rates.get("_税金_一般计税", D(9))
    print("总造价 %s（%s，%s）" % (fee.get("总造价"), price.system_id, price.status))
    print("├ 分部分项 %s = 人工 %s + 材料/机械等 + 管理费+利润（按定额基价汇总）"
          % (fee.get("分部分项"), parts.get("人工费")))
    print("├ 措施 %s = (定额人工费 %s) × %.2f%%  [安全文明环保费+临时设施费+其他总价措施费]"
          % (fee.get("措施"), labor, cs_rate))
    print("├ 规费 %s = (定额人工费 %s + 机械费 %s) × %.2f%%  [社保+公积金+排污]"
          % (fee.get("规费"), parts.get("人工费"), parts.get("机械费"), gf_rate))
    print("└ 税金 %s = (分部分项+措施+其他+规费) × %.2f%%（一般计税）"
          % (fee.get("税金"), tax_rate))
    tot = sum((fee.get(k, D(0)) for k in ("分部分项", "措施", "其他", "规费", "税金")), D(0))
    print("校验：Σ组成项=%.2f，与总造价差 %.2f" % (tot, tot - fee.get("总造价", D(0))))
    print("依据：2017 江西费用定额（措施基数 %s / 规费基数 %s）；费率来源 rates_2017.json（%s）"
          % (rates.get("_基数_措施"), rates.get("_基数_规费"), a.profession))
    return 0 if abs(tot - fee.get("总造价", D(0))) <= D("0.01") else 1


def cmd_fee_coverage(a):
    """官方费用构成（建标[2013]44号）与本项目费率键的对齐检查。"""
    import sys as _sys
    _ws = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if _ws not in _sys.path:
        _sys.path.insert(0, _ws)
    from tools.engine import fee_program
    from tools.engine.fee_structure import coverage, official_items
    rates = fee_program.load_rates_2017(a.profession)
    res = coverage(list(rates.keys()))
    print("官方费用构成（建标[2013]44号）：")
    for line in official_items():
        print("  " + line)
    keys = [k for k in rates if not k.startswith("_")]
    print("\n本项目 2017 费率键 %d 个，落类情况：" % len(keys))
    for grp, labels in res["modeled"].items():
        print("  %-10s %d 项：%s" % (grp, len(labels), "；".join(labels)[:110] or "—"))
    print("未落类键：", res["unmapped_keys"] or "无")
    print("缺口类：", res["missing_groups"] or "无")
    return 0 if not res["missing_groups"] and not res["unmapped_keys"] else 1


def cmd_plan_price(a):
    """组价方案：同码历史套法 → 每清单单位直接费，多方案并列。"""
    import sys as _sys
    _ws = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if _ws not in _sys.path:
        _sys.path.insert(0, _ws)
    from tools.engine.plan_price import plans_for, summarize
    plans = plans_for(a.code)
    if not plans:
        print("NO_PLAN：参考库里没有该清单编码的历史套法")
        return 1
    s = summarize(plans)
    print("组价方案：清单 %s｜方案 %d 个｜直接费 区间 %s ~ %s（中位 %s）"
          % (a.code, s["plans"], s["min"], s["max"], s["median"]))
    for i, p in enumerate(plans[: a.limit], 1):
        flag = ""
        if s["median"] and (p.cost > s["median"] * 10 or p.cost * 10 < s["median"]):
            flag = "  ← 与中位差 10 倍以上，核查定额单位/含量"
        elif p.cost > 500:
            flag = "  ← 单价偏高，优先核查定额单位系数"
        print("  方案%d（%s）直接费 %s%s" % (i, p.source[:24], p.cost, flag))
        for r in p.rows:
            print("    %-8s %-26s 含量 %-8s 基价 %-9s 小计 %s"
                  % (r.quota, r.name[:26], r.content, r.base, r.cost))
    return 0


def cmd_fee(a):
    con = _db(a.dir)
    _ensure_import_schema(con)          # 旧项目补 ref_price/ref_amount 与直价辅助表
    mode = getattr(a, "mode", "auto")
    if getattr(a, "regime", "") == "2017":
        # 2017 体系：基价法，不依赖单价措施人工费 B1，直达 2013 口径那条分支之外
        return composed_fee_2017(con, a.dir)
    n_sub = con.execute("select count(*) from boq_subitem").fetchone()[0]
    n_ref = con.execute("select count(*) from boq_item"
                        " where ref_price is not null or ref_amount is not null").fetchone()[0]
    # D-06 入口判定（2026-11-11 定）：判据只看 n_ref，**忽略 n_sub**。
    # 有清单价（ref_price/ref_amount）的工程一律走入口 B（直价），除非显式 --mode composed/quota。
    # 旧逻辑 `n_sub == 0 and n_ref > 0` 会让"导入一条挂接"就静默换算法：
    # 定额码恰好在库里时它不报错，安静算出一个与表-04 不可比的总造价。
    if mode == "direct" or (mode == "auto" and n_ref > 0):
        if n_ref == 0:
            print("ERROR 直价计费需要清单价（ref_price/ref_amount），先 import-boq-xlsx",
                  file=sys.stderr)
            raise SystemExit(2)
        print("FEE_MODE=direct(%s n_ref=%d n_sub=%d)"
              % ("explicit" if mode == "direct" else "auto", n_ref, n_sub))
        return direct_fee(con, a.dir)
    if mode == "direct":
        # n_ref == 0，上面已拦；留此分支只为读得懂流程
        print("ERROR 直价计费需要清单价（ref_price/ref_amount），先 import-boq-xlsx",
              file=sys.stderr)
        raise SystemExit(2)
    if n_ref > 0:
        # 显式要组价，但这本有清单价 → 必须喊出来，不允许静默换口径
        print("WARN FEE_MODE=composed(explicit n_ref=%d n_sub=%d)"
              " 本工程含清单价，组价结果与直价不同源，不得与表-04 对账；"
              "直价请用 --mode direct" % (n_ref, n_sub))
    else:
        print("FEE_MODE=quota(%s n_ref=0 n_sub=%d)"
              % ("explicit" if mode != "auto" else "auto", n_sub))
    regime = a.regime
    r = compute_fee(con, regime)
    if r.get("unmatched_quota"):
        print("WARN 定额码不在引擎库（不计价、不当 0）：%d 条 %s"
              % (len(r["unmatched_quota"]),
                 ";".join("%s→%s" % (x["清单"], x["子目"])
                          for x in r["unmatched_quota"][:10])))
    if r["missing"]:
        print("WARN 未组价清单（跳过，不猜）：%s" % ",".join(r["missing"]))
    if not r["has_priced"]:
        # 这是「没有可算的东西」（空工程/全部未组价）= 输入不满足 → 2；
        # 与「有清单但缺汇总行」的业务拒出（1）是两件事，别混成一个码。
        print("FEE_RESULT=SKIP 全部清单未组价，不出总造价（措施/其他不代填）")
        con.close()
        return 2
    for it in r["items"]:
        for s in it["subs"]:
            for t in s["traces"]:
                print("  换算 %-6s %-14s %-8s %s → %s"
                      % (t["换算ID"], it["code"], s["quota"], t.get("前", ""), t.get("后", "")))
    print("CALC_STATUS=%s ｜ 口径结论另列（两者不互相背书）" % r["status"])
    caliber, judged = _caliber_table(con, regime)
    print("  口径判定表：")
    for c in caliber:
        print("    %-4s %-16s %s → %s" % (c["级别"], c["依据"], c["证据"][:44], c["结论"]))
    _src = r.get("sources") or {}
    print("其他项目费=%s（%s）｜单价措施费=%s（%s）｜缺源：%s"
          % (r["O"], _src.get("其他项目", "未知"),
             r["B"], _src.get("单价措施", "未知"),
             "、".join(dict.fromkeys(r["缺源"])) or "无"))
    print("取费（%s 试算）：A=%s A1=%s A1调整=%s A2=%s"
          % (regime, r["A"], r["A1"], r["A1_adj"], r["A2"]))
    for row in r["rows"]:
        if "总造价" in str(row[1]):
            continue      # 口径未定时不印总造价，避免被当成结论
        print("  %-4s %-32s %14s" % (row[0], row[1],
              row[2] if row[2] is not None else "缺源·不出数"))
    # subs 必须落进 payload：精确判据（换算前后单价差）要有可读对象，
    # 不能靠“首次才打印”的 stdout 轨迹（2026-11-16 Chief 裁决）。
    def _sub_json(sb):
        return {"quota": sb.get("quota"), "content": sb.get("content"),
                "cvs": sb.get("cvs"),
                "unit_price": sb.get("unit_price"), "amount": sb.get("amount"),
                "cost_split": sb.get("cost_split"),
                "cost_split_sum_delta": sb.get("cost_split_sum_delta"),
                "traces": sb.get("traces") or []}

    payload_items = [{"code": it["code"], "name": it["name"], "unit": it["unit"],
                      "qty": it["qty"], "unit_price": it["unit_price"],
                      "amount": it["amount"],
                      "subs": [_sub_json(sb) for sb in (it.get("subs") or [])]}
                     for it in r["items"]]
    gate_rows = [{"费用代号": row[0], "名称": row[1], "金额": row[2],
                  "source": "computed"} for row in r["rows"]]
    # C/I/K 提到顶层（记录值，从 r["rows"] 直接取，不重算）：
    # rows 在 quota 模式是匿名三元列表、在 direct 模式是 dict，下游各写一套解析就必然分叉。
    # 顶层只给检索键，取不到 → None（不填 0）。
    def _row_amt(code):
        for row in r["rows"]:
            if isinstance(row, dict):
                if str(row.get("费用代号")) == code:
                    return row.get("金额")
            elif len(row) >= 3 and str(row[0]) == code:
                return row[2]
        return None

    payload = {"items": payload_items, "rows": r["rows"],
               "A": r["A"], "A1": r["A1"], "A2": r["A2"],
               "O": r["O"], "B": r["B"], "缺源": r["缺源"],
               "C": _row_amt("五"), "I": _row_amt("九"), "K": _row_amt("十一"),
               "rows_sum": r["rows_sum"], "total": (str(r["total"]) if r["total"] is not None else None),
               "status": r["status"],
               "sources": r.get("sources") or {},
               "B_行": r.get("B_行"), "O_行": r.get("O_行"),
               "B1": r.get("B1"), "B1_行": r.get("B1_行"),
               "口径判定": {
                   "级别": next((c["级别"] for c in caliber
                                 if str(c["级别"]) in ("1", "2", "3") and c["结论"] != "未登记"), None),
                   "依据": next((c["证据"] for c in caliber
                                 if str(c["级别"]) in ("1", "2", "3") and c["结论"] != "未登记"), None),
                   "是否判定": judged,
                   "性质": ("构建指定（init --classification 写入，未回核工程原件）" if judged
                            else "无证据（三级均未登记）"),
                   "不与 status 互证": "status 只表示试算口径下的计算结果，不是口径依据",
               },
               "差额分解": r.get("明细"),
               "规费税金来源": ("规费/税金按取费公式计算（基数 A1/A2 × 费率表），不是 project_summary 照抄；"
                             "O/B 取不到汇总行时记 0 + 缺源"),
               "口径判定表": caliber, "口径已判定": judged,
               "未组价清单": r["missing"],
               "总造价状态": ("试算（口径已判定）" if judged else "未出（口径待核实）")}
    # 防编造门禁：insert 之前判，FAIL 不写库（库函数不接线等于没有门禁）
    gate = _load_total_gate().check({
        "rows": gate_rows,
        "下浮前总造价": r["rows_sum"],
        "total": str(r["total"]) if judged else None,
        "缺证清单": [{"名称": x} for x in r["缺源"]],
        "O": r["O"], "B": r["B"],
        "O_source": "computed", "B_source": "computed",
    })
    if gate["verdict"] != "PASS":
        print("TOTAL_GATE=FAIL 拒绝写 fee_result：")
        for f in gate["findings"]:
            print("  %-26s %s" % (f["code"], f["msg"]))
        con.close()
        return 1
    print("TOTAL_GATE=PASS（Σ明细=%s，total=%s）"
          % (gate["复算"]["Σ明细"], gate["复算"]["total"]))
    emit = bool(judged) and r["total"] is not None      # 出不出数，只在这一处判定
    _tot = str(r["total"]) if emit else None
    if _tot is not None and _tot.strip() in ("None", "null", ""):
        # 业务拒出（拒绝写库），显式 1
        print("内部错误：total 被字符串化成 %r，拒绝写库" % _tot, file=sys.stderr)
        raise SystemExit(1)
    con.execute("insert into fee_result(regime,payload,total,created_at,last_log_id)"
                " values(?,?,?,datetime('now'),?)",
                (regime, json.dumps(payload, ensure_ascii=False, default=str), _tot,
                 _last_log_id(con)))
    con.commit()
    con.close()
    if not emit:
        why = ("口径待核实：三级判定均无登记值" if not judged
               else "基数缺源：%s" % "、".join(dict.fromkeys(r["缺源"])))
        print("FEE_RESULT=TOTAL_UNVERIFIED %s" % why)
        print("  按组内契约不出总造价（fee_result.total=NULL）；表-04/XML 不得据此出件。")
        if r["rows_sum"]:
            print("  Σ组成行=%s（口径已判定且组成项齐时才采用）" % r["rows_sum"])
        return 1
    print("OK fee regime=%s total=%s（Σ组成行=%s）" % (regime, r["total"], r["rows_sum"]))
    return 0


def _lo():
    spec = importlib.util.spec_from_file_location(
        "lo_uno_cli", os.path.join(WS, "tools", "libreoffice", "lo_uno.py"))
    lo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lo)
    return lo


def _fmt(lo, doc, code):
    nfs = doc.getNumberFormats()
    loc = lo.uno.createUnoStruct("com.sun.star.lang.Locale")
    loc.Language, loc.Country = "zh", "CN"
    k = nfs.queryKey(code, loc, False)
    return k if k != -1 else nfs.addNew(code, loc)


def cmd_report(a):
    con = _db(a.dir)
    require_tax_confirmed(con)          # 计税未确认：审定报表不出
    last = con.execute("select * from fee_result order by id desc limit 1").fetchone()
    if last is not None and last["total"] is None:
        # 契约：总造价缺源 → 缺源即拒出，不出报表（与 export-xml 同一口径）
        print("ERROR 缺源即拒出：fee_result.total 为空（工程库无 project_summary 汇总行或基数缺源），"
              "不出报表；本工程只能作缺源试算件", file=sys.stderr)
        con.close()
        return 1
    if not last:
        raise SystemExit("还没有取费结果（先 fee）")
    payload = json.loads(last["payload"])
    # 直价报告：先复核「库内 fee_result 与当前源表是否一致」，防止源行被删后仍出旧报表
    if payload.get("mode") == "direct":
        cur = compute_direct(con)
        drift = []
        if cur.get("缺源清单"):
            drift.append("缺源：" + "；".join(cur["缺源清单"]))
        elif D(cur["total"]) != D(payload["total"]):
            drift.append("库内 fee_result 总造价 %s ≠ 当前源重算 %s"
                         % (payload["total"], cur["total"]))
        if drift:
            print("REPORT_SOURCE_DRIFT 报告与当前源表不一致：" + "；".join(drift))
            print("  拒绝出报表（先重跑 fee --mode direct）", file=sys.stderr)
            raise SystemExit(1)
    items = payload["items"]
    rows = [(r.get("费用代号"), r.get("名称"), r.get("金额")) if isinstance(r, dict) else tuple(r)
            for r in payload["rows"]]      # 直价 V2 行是 dict（含 source），报表兼容两种形状
    proj = con.execute("select * from project limit 1").fetchone()
    con.close()
    lo = _lo()
    out = os.path.join(a.dir, "out")
    os.makedirs(out, exist_ok=True)
    files = []
    with lo.LoSession(log=os.path.join(lo.TEMP_DIR, "soffice_cli.log")) as sess:
        # 表-08
        doc = sess.desktop.loadComponentFromURL("private:factory/scalc", "_blank", 0,
                                                (lo.prop("Hidden", True),))
        sh = doc.getSheets().getByIndex(0)
        sh.Name = "分部分项与单价措施"
        widths = [800, 3000, 5600, 1100, 2000, 2600, 2700]
        for i, w in enumerate(widths):
            sh.getColumns().getByIndex(i).Width = w
        rng = sh.getCellRangeByName("A1:G1")
        rng.merge(True)
        c = sh.getCellByPosition(0, 0)
        c.String = "分部分项工程和单价措施项目清单与计价表（%s）" % proj["name"]
        c.CharWeight = c.CharWeightAsian = 150.0
        c.CharHeight = c.CharHeightAsian = 13.0
        heads = ["序号", "项目编码", "项目名称", "计量单位", "工程量",
                 "综合单价（元）", "合价（元）"]
        for i, h in enumerate(heads):
            cell = sh.getCellByPosition(i, 2)
            cell.String = h
            cell.CharWeight = cell.CharWeightAsian = 150.0
            cell.CellBackColor = 0xE8EEF7
        r = 3
        fm = _fmt(lo, doc, "#,##0.00")
        for i, it in enumerate(items):
            vals = [i + 1, it["code"], it["name"], it["unit"], float(it["qty"]),
                    float(it["unit_price"]), float(it["amount"])]
            for col, v in enumerate(vals):
                cell = sh.getCellByPosition(col, r)
                if isinstance(v, str):
                    cell.String = v
                else:
                    cell.setValue(v)
                    cell.NumberFormat = _fmt(lo, doc, "0" if col == 0 else "#,##0.00")
            r += 1
        p = os.path.join(out, "表-08_分部分项与单价措施.ods")
        doc.storeToURL(lo.file_url(p), (lo.prop("FilterName", "calc8"),
                                        lo.prop("Overwrite", True)))
        doc.storeToURL(lo.file_url(p.replace(".ods", ".pdf")),
                       (lo.prop("FilterName", "calc_pdf_Export"),
                        lo.prop("Overwrite", True)))
        try:
            doc.setModified(False)
        except Exception:
            pass
        doc.close(False)
        files += [p, p.replace(".ods", ".pdf")]

        # 费用汇总
        doc = sess.desktop.loadComponentFromURL("private:factory/scalc", "_blank", 0,
                                                (lo.prop("Hidden", True),))
        sh = doc.getSheets().getByIndex(0)
        sh.Name = "费用汇总"
        for i, w in enumerate([1000, 6000, 3600]):
            sh.getColumns().getByIndex(i).Width = w
        rng = sh.getCellRangeByName("A1:C1")
        rng.merge(True)
        c = sh.getCellByPosition(0, 0)
        c.String = "单位工程费用汇总表（%s，%s）" % (proj["name"], last["regime"])
        c.CharWeight = c.CharWeightAsian = 150.0
        for i, h in enumerate(["序号", "费用名称", "金额（元）"]):
            cell = sh.getCellByPosition(i, 2)
            cell.String = h
            cell.CharWeight = cell.CharWeightAsian = 150.0
            cell.CellBackColor = 0xE8EEF7
        r = 3
        for row in rows:
            for col, v in enumerate(row):
                cell = sh.getCellByPosition(col, r)
                if col == 2:
                    cell.setValue(float(v))
                    cell.NumberFormat = _fmt(lo, doc, "#,##0.00")
                else:
                    cell.String = str(v)
            r += 1
        # 下浮/待核实说明：总造价必须同时展示「下浮前 / 下浮后」
        total_status = payload.get("总造价状态", "可用")
        dc = payload.get("下浮") or {}
        if dc.get("系数"):
            r += 1
            cell = sh.getCellByPosition(0, r)
            cell.String = ("※ 下浮 %s：下浮前 %s → 下浮后 %s（下浮额 %s）；"
                           "下浮系数合同/招标依据待核实"
                           % (dc.get("系数"), payload.get("下浮前总造价", "?"),
                              payload.get("total", "?"), dc.get("下浮额", "?")))
            cell.CharWeight = cell.CharWeightAsian = 150.0
            r += 1
            cell = sh.getCellByPosition(0, r)
            cell.String = ("说明：本表「七 工程总造价」为下浮后金额（＝表-04 总造价 %s），"
                           "下浮前金额见上行；下浮依据未取得前不作合法/不当认定。"
                           % payload.get("源表总造价", "?"))
        elif total_status != "可用":
            r += 1
            cell = sh.getCellByPosition(0, r)
            cell.String = "※ 待核实：表-04 源表总造价 = %s（%s）" % (
                payload.get("源表总造价", "?"), total_status)
            cell.CharWeight = cell.CharWeightAsian = 150.0
            r += 1
            cell = sh.getCellByPosition(0, r)
            cell.String = "说明：%s；本表总造价取直价重算值。" % (
                payload.get("源表总造价状态", total_status))
        p2 = os.path.join(out, "费用汇总表.ods")
        doc.storeToURL(lo.file_url(p2), (lo.prop("FilterName", "calc8"),
                                         lo.prop("Overwrite", True)))
        doc.storeToURL(lo.file_url(p2.replace(".ods", ".pdf")),
                       (lo.prop("FilterName", "calc_pdf_Export"),
                        lo.prop("Overwrite", True)))
        try:
            doc.setModified(False)
        except Exception:
            pass
        doc.close(False)
        files += [p2, p2.replace(".ods", ".pdf")]

    for f in files:
        print("REPORT %8d B %s" % (os.path.getsize(f), f))
    print("TOTAL_STATUS=%s" % payload.get("总造价状态", "可用"))
    print("OK report total=%s regime=%s" % (last["total"], last["regime"]))
    return 0


def _export_demo(a):
    """显式演示（--demo）：用固定合成样例生成「演示合成」XML，文件名带标识，不得当交付件。"""
    p5 = os.path.join(WS, "tools", "interface", "p5_gen_v35.py")
    if not os.path.exists(p5):
        raise SystemExit("缺 P5 生成器：%s" % p5)
    py = r"D:\工作\audit\.venv\Scripts\python.exe"
    # 演示件带演示金额（由 PoC 演示常量派生，不写具体数：写了就会被作废值门禁判残留）。
    # 若落在 out\jx_interface\gen\，既会被该门禁判残留，又是**归档区**（界面已把旧作废件归档）。
    # 所以演示生成一律进临时目录，用后即删：gen\ 里不留带演示金额的件。
    tmpd = tempfile.mkdtemp(prefix="p5demo_")
    try:
        r = subprocess.run([py, p5, "--demo", "--outdir", tmpd], capture_output=True,
                           timeout=600, env=dict(os.environ, PYTHONUTF8="1"))
        if r.returncode != 0:
            raise SystemExit("P5 演示生成失败：%s"
                             % r.stderr.decode("utf-8", "replace")[-500:])
        pick = "2017一般.xml" if a.version.upper() == "V3.5" else "2024一般.xml"
        src = os.path.join(tmpd, pick)
        if not os.path.exists(src):
            raise SystemExit("缺演示 XML：%s" % src)
        dst = os.path.join(a.dir, "out", "电子标书_演示合成_%s.xml" % a.version.upper())
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)
    print("DEMO 演示合成件（固定 10 清单样例，非本项目数据，不得作为交付件）")
    print("OK export-xml --demo %s → %s (%d B)"
          % (a.version.upper(), dst, os.path.getsize(dst)))
    return 0


def cmd_export_xml(a):
    """只从 project.db 出件，**无任何隐式合成回退**；演示必须显式 --demo。"""
    if getattr(a, "demo", False):
        return _export_demo(a)
    db_path = os.path.join(a.dir, "project.db")
    if not os.path.exists(db_path):
        print("ERROR 缺 project.db：请先 init / import-csv；export-xml 不提供合成回退"
              "（自测请显式加 --demo）", file=sys.stderr)
        raise SystemExit(2)
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    _ensure_schema(con)
    # ① 计税门禁最前：与清单数无关，任何项目都先过
    require_tax_confirmed(con)
    n = con.execute("select count(*) from boq_item").fetchone()[0]
    con.close()
    if n == 0:
        print("ERROR 项目无清单项，先 import-csv / import-boq-xlsx（不生成任何 XML）",
              file=sys.stderr)
        raise SystemExit(2)
    py = r"D:\工作\audit\.venv\Scripts\python.exe"
    script = os.path.join(WS, "tools", "interface", "p5_from_project.py")
    r = subprocess.run([py, script, "--dir", a.dir], capture_output=True,
                       timeout=600, env=dict(os.environ, PYTHONUTF8="1"))
    out = r.stdout.decode("utf-8", "replace")
    err = r.stderr.decode("utf-8", "replace")
    print(out.rstrip())
    if err.strip():
        print(err.rstrip(), file=sys.stderr)
    if r.returncode != 0:
        raise SystemExit(r.returncode)
    print("OK export-xml (from project.db) version=V3.5 dir=%s" % a.dir)
    return 0
    return 0


def cmd_status(a):
    con = _db(a.dir)
    proj = con.execute("select * from project limit 1").fetchone()
    ni = con.execute("select count(*) from boq_item").fetchone()[0]
    ns = con.execute("select count(*) from boq_subitem").fetchone()[0]
    nc = con.execute("select count(*) from conversion_instance").fetchone()[0]
    nf = con.execute("select count(*) from fee_result").fetchone()[0]
    last = con.execute("select regime,total from fee_result order by id desc limit 1").fetchone()
    con.close()
    print("project=%s boq=%s tax=%s" % (proj["name"], proj["boq_standard"], proj["tax_method"]))
    if proj["tax_confirmed_by"]:
        print("tax_confirm=已确认 by=%s at=%s basis=%s" % (
            proj["tax_confirmed_by"], proj["tax_confirmed_at"], proj["tax_basis"]))
    else:
        print("tax_confirm=未确认（导出 XML / 审定报表会被阻断，先 confirm-tax）")
    print("items=%d subitems=%d conversions=%d fee_runs=%d" % (ni, ns, nc, nf))
    if last:
        print("last_fee regime=%s total=%s" % (last["regime"], last["total"]))
    keys = proj.keys()

    def _opt(k, dft="—"):
        """可选列兜底：新工程 / 非真实工程没有这些列，缺列不等于错，但不能崩。"""
        if k not in keys or proj[k] is None:
            return dft
        return proj[k]

    if "project_kind" in keys and proj["project_kind"] == "real":
        print("kind=real road=%s price_grade=%s caliber=%s"
              % (_opt("road"), _opt("price_grade"), _opt("caliber")))
        print("源：settle=%s" % (os.path.basename(_opt("source_settle", "")) or "—"))
        print("    audit =%s" % (os.path.basename(_opt("source_audit", "")) or "—"))
    con = _db(a.dir)
    if "version_info" in _tables(con):
        for v in con.execute("select ver,label,total from version_info order by ver"):
            print("  %-3s %-18s 总造价=%s" % (v["ver"], v["label"], v["total"]))
    if "audit_diff" in _tables(con):
        n = con.execute("select count(*) from audit_diff").fetchone()[0]
        s = con.execute("select sum(diff_amount) from audit_diff").fetchone()[0]
        na = con.execute("select count(*) from audit_diff where in_analysis=0").fetchone()[0]
        n_null = con.execute(
            "select count(*) from audit_diff where diff_amount is null").fetchone()[0]
        print("audit_diff 行=%d 合计=%.2f 未进增减分析=%d%s"
              % (n, s or 0, na,
                 "  （WARN %d 行审减额为空，未进合计）" % n_null if n_null else ""))
        for r in con.execute("""select reason_code, count(*) n, sum(diff_amount) s
                                from audit_diff group by reason_code order by abs(s) desc"""):
            print("  %-16s 条=%-4d 金额=%.2f" % (r["reason_code"], r["n"], r["s"] or 0))
    if "check_result" in _tables(con):
        n = con.execute("select count(*) from check_result").fetchone()[0]
        f = con.execute("select count(*) from check_result where verdict='FAIL'").fetchone()[0]
        src = con.execute("select count(*) from check_result where verdict='SOURCE'").fetchone()[0]
        print("checks=%d FAIL=%d SOURCE(源表发现)=%d" % (n, f, src))
    con.close()
    return 0


def _tables(con):
    return set(r[0] for r in con.execute("select name from sqlite_master where type='table'"))


def _ensure_edit_schema(con):
    """P6.3 编辑所需列/表（幂等）。"""
    cols = [r[1] for r in con.execute("PRAGMA table_info(boq_subitem)")]
    for name, typ in (("price_grade", "TEXT"), ("unit_price", "NUMERIC"),
                      ("price_src", "TEXT"), ("updated_at", "TEXT")):
        if name not in cols:
            con.execute("ALTER TABLE boq_subitem ADD COLUMN %s %s" % (name, typ))
    cols = [r[1] for r in con.execute("PRAGMA table_info(conversion_instance)")]
    for name, typ in (("rule_uid", "TEXT"), ("rule_desc", "TEXT"), ("target", "TEXT"),
                      ("coef", "NUMERIC"), ("basis_file", "TEXT"), ("link_source", "TEXT"),
                      ("created_at", "TEXT")):
        if name not in cols:
            con.execute("ALTER TABLE conversion_instance ADD COLUMN %s %s" % (name, typ))
    cols = [r[1] for r in con.execute("PRAGMA table_info(project)")]
    for name, typ in (("price_grade", "TEXT"), ("caliber", "TEXT"), ("road", "TEXT"),
                      ("project_kind", "TEXT"), ("classification_id", "TEXT")):
        if name not in cols:
            con.execute("ALTER TABLE project ADD COLUMN %s %s" % (name, typ))
    con.execute("""CREATE TABLE IF NOT EXISTS operation_log(
        id INTEGER PRIMARY KEY, ts TEXT, action TEXT, target TEXT, payload TEXT,
        result TEXT, operator TEXT)""")
    con.commit()


def _op_json(**kw):
    """机器可读单行：界面 W3 解析 op 结果用（人读输出保持原样）。"""
    print("OP_JSON=" + json.dumps(kw, ensure_ascii=False, default=str))


def _oplog(con, action, target, payload, result, operator=None):
    """写操作日志，返回 log id（界面撤销要用它定位）。"""
    cur = con.execute("insert into operation_log(ts,action,target,payload,result,operator)"
                " values(datetime('now'),?,?,?,?,?)",
                (action, target, json.dumps(payload, ensure_ascii=False)
                 if not isinstance(payload, str) else payload, result,
                 operator or os.environ.get("JXJIA_OPERATOR")
                 or os.environ.get("USERNAME") or "local"))
    return cur.lastrowid


def _rule_convs(con, item_id, quota, exclude_cv_id=None):
    """取该 (清单, 定额) 上生效的 RULE 换算；已撤销的不算。"""
    if "conversion_instance" not in _tables(con):
        return []
    cols = [r[1] for r in con.execute("PRAGMA table_info(conversion_instance)")]
    need = ("rule_uid", "rule_desc", "target", "coef")
    if not all(c in cols for c in need):
        return []          # 编辑 schema 未建：这一行上没有可消费的换算
    rows = con.execute(
        "select id,rule_uid,rule_desc,target,coef from conversion_instance"
        " where item_id=? and quota_code=? and status<>'revoked' order by id",
        (item_id, quota)).fetchall()
    out = []
    for r in rows:
        if exclude_cv_id is not None and r["id"] == exclude_cv_id:
            continue
        if r["target"] and r["coef"]:
            out.append({"id": r["id"], "rule_uid": r["rule_uid"], "desc": r["rule_desc"],
                        "target": r["target"], "coef": str(r["coef"])})
    return out


def _apply_rule_convs(cons, convs):
    """换算系数乘到目标费用项（人工/材料/机械）。

    目标项在定额里不存在时**明确写「不适用」**，不是静默按原值计价
    （2026-11-16：上一版在真实库上完全不消费换算，用户点「用这条换算」单价不动）。
    """
    traces, applied = [], 0
    for cv in convs:
        hit = [c for c in cons if c["kind"] == cv["target"]]
        if not hit:
            traces.append({"换算ID": cv["id"], "源": "conversion_instance", "类型": "换算不适用",
                           "对象": cv["target"],
                           "校验": "该定额无 %s 项，换算不适用（不是静默按原值）" % cv["target"]})
            continue
        k = D(cv["coef"])
        for c in hit:
            before = c["price"]
            c["price"] = money(c["price"] * k)
            traces.append({"换算ID": cv["id"], "源": "conversion_instance", "类型": "系数换算",
                           "对象": "%s %s" % (c["kind"], c["name"]),
                           "前": str(before), "后": str(c["price"]), "系数": str(k),
                           "规则": cv["desc"], "校验": "目标费用项 × 系数"})
            applied += 1
    return traces, applied


def _engine_amount_ex(con, item_id, qty, comps, exclude_cv_id=None):
    """清单金额（引擎重算口径）：清单量 × Σ(子目含量 × 子目综合单价)，含生效换算。

    comps: [(quota_code, content), ...]；exclude_cv_id 用于算「换算前」。
    任一子目取不到定额价 → None（不猜、不当 0）。
    """
    if qty in (None, "") or not comps:
        return None
    total = D(0)
    for quota, content in comps:
        cons, _chk = quota_lib.consumption(str(quota))
        if cons is None:
            return None
        _tr, _n = _apply_rule_convs(cons, _rule_convs(con, item_id, str(quota), exclude_cv_id))
        up = engine.unit_price(cons, "2013")
        if not up or up.get("金额") is None:
            return None                      # 取不到子目单价：不出金额，不当 0
        total += up["金额"] * D(str(content))
    try:
        return {"unit_price": str(money(total)), "amount": str(money(total * D(str(qty))))}
    except Exception:
        return None


def _impact(code, before, after, basis, source, note=None, reason_code=None):
    """impact 块（schema 见组内裁决 2026-11-16）。

    source 只许 recorded / unrecorded；取不到前后值时必须 source=unrecorded、
    delta_amount=null，并打印一行说明为什么——不许用“重算两遍”顶替（那是推定值）。
    """
    d = {"scope": "boq_item", "code": code, "before": before, "after": after,
         "delta_amount": None, "basis": basis, "source": source}
    if source == "recorded":
        if before is None or after is None:
            # 自称 recorded 却缺一半，比 unrecorded 危险（2026-11-16 文书 #3）：
            # 读者以为记全了，实际前后不齐。一律降级并给原因码。
            d["source"] = "unrecorded"
            d["reason_code"] = reason_code or ("NO_BASE" if before is None else "NO_AFTER")
            d["note"] = note or ("改前金额取不到（%s）" % ("无改前组价/无基价"
                                                          if before is None else "改后不成立"))
        else:
            try:
                _delta = money(D(after["amount"]) - D(before["amount"]))
                d["delta_amount"] = str(_delta)
                if _delta == 0:
                    # 真无变化 vs before 取晚了：只凭金额分不出，必须给码（2026-11-16 文书请求）
                    d["reason_code"] = reason_code or "SAME_COMPOSITION"
                    d["note"] = note or "本次改动与改前金额一致（真无变化，不是取不到 before）"
            except Exception:
                d["source"] = "unrecorded"
                d["reason_code"] = "UNKNOWN"
                d["note"] = "前后值存在但无法相减（类型异常）"
    if note:
        d["note"] = note
    if d["source"] == "unrecorded":
        # 机器可读的“为什么记不到”，枚举固定，避免文书靠中文关键词分档
        d["reason_code"] = (reason_code
                            or ("NO_AFTER" if after is None
                                else "NO_BASE" if before is None else "UNKNOWN"))
        print("  IMPACT_UNRECORDED %s：%s" % (code, d.get("note") or "取不到前后金额"))
    return d


def revoke_edit(con, kind, target_id=None, code=None):
    """撤销：换算实例置 revoked；组价整条撤销（留 before 快照）。返回 (ok, msg)。"""
    _ensure_edit_schema(con)
    if kind == "conv":
        rows = con.execute(
            "select id,cv_id,quota_code,rule_uid,rule_desc,coef,status,item_id"
            " from conversion_instance where status<>'revoked'"
            + (" and id=?" if target_id else "") + " order by id desc",
            ((target_id,) if target_id else ())).fetchall()
        if not rows:
            return False, "没有可撤销的换算实例"
        r = rows[0]
        # 先算 before（换算仍生效时的金额），再置 revoked 算 after —— 顺序反了会让 Δ 恒为 0
        _item = con.execute("select id,code,qty from boq_item where id=?",
                            (r["item_id"],)).fetchone()
        _sub = con.execute("select content from boq_subitem where item_id=? and quota_code=?"
                           " order by id limit 1", (r["item_id"], r["quota_code"])).fetchone()
        _comps = [(r["quota_code"], _sub["content"])] if _sub else []
        _imp = _impact(_item["code"] if _item else str(r["item_id"]),
                       _engine_amount_ex(con, r["item_id"], _item["qty"] if _item else None, _comps)
                       if _item else None,
                       _engine_amount_ex(con, r["item_id"], _item["qty"] if _item else None,
                                         _comps, exclude_cv_id=r["id"]) if _item else None,
                       "engine_recalc（撤销该换算后重算）", "recorded")
        con.execute("update conversion_instance set status='revoked' where id=?", (r["id"],))
        _oplog(con, "revoke-conv", str(r["item_id"]),
               {"id": r["id"], "quota": r["quota_code"], "rule_uid": r["rule_uid"],
                "coef": r["coef"], "impact": _imp}, "revoked")
        con.commit()
        return True, "撤销换算实例 #%s（%s，系数 %s）" % (r["id"], r["rule_desc"], r["coef"])
    if kind == "composition":
        item = con.execute("select id,code from boq_item where code=? or code like ?",
                           (code, (code or "") + "%")).fetchone() if code else None
        if not item:
            return False, "清单不存在：%s" % code
        before = [dict(x) for x in con.execute(
            "select quota_code,content,price_grade,unit_price from boq_subitem where item_id=?",
            (item["id"],))]
        if not before:
            return False, "该清单没有组价可撤销"
        _qty = con.execute("select qty from boq_item where id=?", (item["id"],)).fetchone()["qty"]
        _imp = _impact(item["code"],
                       _engine_amount_ex(con, item["id"], _qty,
                                         [(b["quota_code"], b["content"]) for b in before]),
                       None,
                       "engine_recalc（撤销后无子目，after 不成立）", "unrecorded",
                       note="整条组价被删除：after 无子目可算，只记 before 供撤销前对照",
                       reason_code="NO_AFTER")
        con.execute("delete from boq_subitem where item_id=?", (item["id"],))
        _oplog(con, "revoke-composition", item["code"],
               {"before": before, "impact": _imp}, "deleted")
        con.commit()
        return True, "撤销清单 %s 的组价（原 %d 条）" % (item["code"], len(before))
    return False, "未知撤销类型：%s" % kind


def replay_edit(con, op_id):
    """重放：按 operation_log 里的一条历史动作重新执行（留 REPLAY 痕迹）。"""
    _ensure_edit_schema(con)
    r = con.execute("select * from operation_log where id=?", (op_id,)).fetchone()
    if not r:
        return False, "操作不存在：#%s" % op_id
    payload = json.loads(r["payload"]) if r["payload"] else {}
    action, target = r["action"], r["target"]
    if action == "set-composition":
        comps = "|".join("%s:%s" % (q, c) for q, c in payload.get("comps", []))
        if not comps:
            return False, "该操作没有可重放的组价参数"
        item = con.execute("select id,code from boq_item where code=?", (target,)).fetchone()
        if not item:
            return False, "清单不存在：%s" % target
        con.execute("delete from boq_subitem where item_id=?", (item["id"],))
        item_row = con.execute("select ref_price from boq_item where id=?", (item["id"],)).fetchone()
        src_price = item_row["ref_price"] if item_row else None
        for quota, content in payload["comps"]:
            pr = lookup_quota_price(quota)
            grade = pr["grade"]
            price = pr.get("base") if pr["found"] else None
            if grade != "REAL":
                grade = "SRC_COPIED" if (src_price and float(src_price) > 0) else "PENDING"
            con.execute("""insert into boq_subitem(item_id,quota_code,content,price_grade,
                unit_price,price_src,updated_at) values(?,?,?,?,?,?,datetime('now'))""",
                        (item["id"], quota, content, grade,
                         float(price) if price is not None else None, pr.get("lib", "")))
        _qty = con.execute("select qty from boq_item where id=?", (item["id"],)).fetchone()["qty"]
        _imp = _impact(target,
                       _engine_amount_ex(con, item["id"], _qty,
                                         [(x[0], x[1]) for x in payload.get("comps", [])]),
                       _engine_amount_ex(con, item["id"], _qty,
                                         [(q, c) for q, c in payload.get("comps", [])]),
                       "engine_recalc（重放前后同一组参数，差额应为 0）", "recorded")
        _oplog(con, "replay-composition", target,
               dict(payload, impact=_imp), "replayed from #%s" % op_id)
        con.commit()
        return True, "重放组价 #%s → %s（%s）" % (op_id, target, comps)
    if action == "apply-conv":
        item = con.execute("select id,code from boq_item where code=?", (target,)).fetchone()
        if not item:
            return False, "清单不存在：%s" % target
        con.execute("""insert into conversion_instance(item_id,cv_id,quota_code,status,rule_uid,
            rule_desc,target,coef,basis_file,link_source,created_at)
            values(?,?,?,?,?,?,?,?,?,?,datetime('now'))""",
                    (item["id"], "RULE", payload.get("quota", ""), "draft（待单价重算）",
                     payload.get("rule_uid", ""), payload.get("rule_uid", ""),
                     payload.get("target", ""), payload.get("coef", 0),
                     payload.get("basis", ""), "REPLAY"))
        _imp = _impact(target, None, None, "n/a（换算未接入单价重算）", "unrecorded",
                       note="重放换算同 apply-conv：仅落实例，金额影响待换算进入单价重算",
                       reason_code="NOT_CONSUMED")
        _oplog(con, "replay-conv", target, dict(payload, impact=_imp),
               "replayed from #%s" % op_id)
        con.commit()
        return True, "重放换算 #%s → %s（%s）" % (op_id, target, payload.get("rule_uid", ""))
    return False, "该动作不支持重放：%s" % action


def cmd_revoke(a):
    con = _db(a.dir)
    ok, msg = revoke_edit(con, a.kind, a.id, a.code)
    con.close()
    _op_json(ok=ok, action="revoke-edit", kind=a.kind, id=a.id, code=a.code, msg=msg)
    print(("OK " if ok else "FAIL ") + msg)
    return 0 if ok else 5


def cmd_replay(a):
    con = _db(a.dir)
    ok, msg = replay_edit(con, a.id)
    con.close()
    print(("OK " if ok else "FAIL ") + msg)
    return 0 if ok else 5


def cmd_editlog(a):
    con = _db(a.dir)
    _ensure_edit_schema(con)
    rows = con.execute("select * from operation_log order by id desc limit ?", (a.limit,)).fetchall()
    con.close()
    print(json.dumps([dict(r) for r in rows], ensure_ascii=False, indent=1) if a.json else
          "\n".join("%-19s %-18s %-16s %-28s %s" % (r["ts"], r["action"], r["target"],
                                                  r["result"], (r["payload"] or "")[:50])
                    for r in rows))
    return 0


QUOTA_CACHE = {}


def _sjms_paths():
    sj = os.environ.get("SJMS_OUT") or r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out"
    return os.path.join(sj, "定额库.csv"), os.path.join(sj, "消耗量.csv")


def lookup_quota_price(code):
    """2004 序列真单价：按定额编号取基价（定额库）与 Σ(消耗量×单价) 复算。

    返回 {found, lib, name, unit, base, recomputed, diff, grade, reason, file}
    grade: REAL（2004 库有基价且复算一致）/ PENDING（无记录或无消耗量明文）
    """
    if not QUOTA_CACHE:
        q, c = _sjms_paths()
        lib = {}
        cons = {}
        if os.path.exists(q):
            with open(q, encoding='utf-8-sig') as f:
                for r in csv.DictReader(f):
                    cd = (r.get("编号") or "").strip()
                    cd2 = (r.get("编号2") or "").strip()
                    try:
                        base = Decimal(str(r.get("基价") or "0"))
                    except Exception:
                        base = Decimal(0)
                    nm = (r.get("名称") or "").strip()
                    if not cd or base <= 0 or nm in ("", "J基价", "基价"):
                        continue
                    rec = {"lib": r.get("库"), "file": r.get("文件"), "code": cd, "code2": cd2,
                           "name": nm, "unit": (r.get("单位") or "").strip(),
                           "base": base}
                    lib.setdefault(cd, rec)
                    if cd2:
                        lib.setdefault(cd2, rec)
        if os.path.exists(c):
            agg = {}
            with open(c, encoding='utf-8-sig') as f:
                for r in csv.DictReader(f):
                    cd = (r.get("定额编号") or "").strip()
                    try:
                        amt = Decimal(str(r.get("合价") or "0"))
                    except Exception:
                        amt = Decimal(0)
                    agg[cd] = agg.get(cd, Decimal(0)) + amt
            cons = agg
        QUOTA_CACHE["lib"] = lib
        QUOTA_CACHE["cons"] = cons
    lib, cons = QUOTA_CACHE["lib"], QUOTA_CACHE["cons"]
    rec = lib.get((code or "").strip())
    if not rec:
        return {"found": False, "grade": "PENDING", "code": code,
                "reason": "sjms 定额库无此定额记录（或无基价）；2017 序列无消耗量明文 → 单价待定"}
    recomputed = cons.get(rec["code"])
    diff = (recomputed - rec["base"]) if recomputed is not None else None
    grade = "REAL" if (recomputed is not None and abs(diff) <= max(Decimal("0.02"),
                                                                 rec["base"] * Decimal("0.0005"))) else "PENDING"
    return {"found": True, "grade": grade, "code": rec["code"], "lib": rec["lib"],
            "file": rec["file"], "name": rec["name"], "unit": rec["unit"], "base": str(rec["base"]),
            "recomputed": str(recomputed) if recomputed is not None else None,
            "diff": str(diff) if diff is not None else None,
            "reason": "" if grade == "REAL" else "基价与 Σ(消耗量×单价) 不一致或消耗量缺失"}


def cmd_price_grade(a):
    r = lookup_quota_price(a.quota)
    print("quota=%s found=%s grade=%s" % (a.quota, r["found"], r["grade"]))
    print("  " + (r.get("reason") or "OK"))
    if r["found"]:
            print("  名称=%s 单位=%s 基价=%s 复算=%s 差=%s 来源=%s/%s"
              % (r["name"], r["unit"], r["base"], r["recomputed"], r["diff"],
                 r.get("lib", ""), r.get("file", "")))
    if a.json:
        print(json.dumps(r, ensure_ascii=False))
    return 0 if r["grade"] == "REAL" else 3


def cmd_set_composition(a):
    con = _db(a.dir)
    _ensure_edit_schema(con)
    _ensure_import_schema(con)      # import-csv 工程没有 ref_price 列；该补列只增不删、幂等
    row = con.execute("select id,code,name from boq_item where code=? or code like ?",
                      (a.code, a.code + "%")).fetchone()
    if not row:
        raise SystemExit("清单不存在：%s" % a.code)
    comps = _parse_comps(a.comps)
    before = [{"quota": r[0], "content": str(r[1])} for r in con.execute(
        "select quota_code,content from boq_subitem where item_id=? order by id", (row["id"],))]
    con.execute("delete from boq_subitem where item_id=?", (row["id"],))
    item = con.execute("select ref_price from boq_item where id=?", (row["id"],)).fetchone()
    src_price = item["ref_price"] if item else None
    n_real = n_pending = 0
    detail = []
    for quota, content in comps:
        pr = lookup_quota_price(quota)
        grade = pr["grade"]
        price = pr.get("base") if pr["found"] else None
        note = (pr.get("lib", "") + "/" + pr.get("file", "")) if pr["found"] else pr.get("reason", "")
        if grade != "REAL":
            # 2017 序列无消耗量明文：单价口径固定「源自源表·未复算」（清单层参考价，不在子目上编价）
            grade = "SRC_COPIED" if (src_price and float(src_price) > 0) else "PENDING"
            note = ("清单参考单价 %s（源自源表·未复算）" % src_price) if grade == "SRC_COPIED" \
                else "无源表单价且无可复算依据 → 待询价"
        con.execute("""insert into boq_subitem(item_id,quota_code,content,price_grade,unit_price,
            price_src,updated_at) values(?,?,?,?,?,?,datetime('now'))""",
                    (row["id"], quota, content, grade, float(price) if price is not None else None, note))
        if grade == "REAL":
            n_real += 1
        else:
            n_pending += 1
        detail.append({"quota": quota, "content": str(content), "grade": grade,
                       "unit_price": price, "reason": note})
    allg = con.execute("select price_grade from boq_subitem").fetchall()
    proj_grade = "REAL" if any(g[0] == "REAL" for g in allg) else "PENDING"
    con.execute("update project set price_grade=? where id=(select min(id) from project)", (proj_grade,))
    _qty = con.execute("select qty from boq_item where id=?", (row["id"],)).fetchone()["qty"]
    _imp = _impact(row["code"],
                   _engine_amount_ex(con, row["id"], _qty,
                                     [(b["quota"], b["content"]) for b in before]),
                   _engine_amount_ex(con, row["id"], _qty, comps),
                   "engine_recalc（quota_lib 基价 × 含量 × 清单量，与 compute_fee 同一口径）",
                   "recorded")
    log_id = _oplog(con, "set-composition", row["code"],
           {"comps": comps, "detail": detail, "before": before, "impact": _imp},
           "REAL=%d SRC/PENDING=%d project_price_grade=%s" % (n_real, n_pending, proj_grade))
    con.commit()
    con.close()
    _op_json(ok=True, action="set-composition", item=row["code"], item_id=row["id"],
             before=before, after=comps, detail=detail, real=n_real,
             pending=n_pending, project_price_grade=proj_grade, log_id=log_id)
    print("OK set-composition item=%s comps=%d REAL=%d SRC/PENDING=%d project_price_grade=%s"
          % (row["code"], len(comps), n_real, n_pending, proj_grade))
    if n_pending:
        print("  注：2017 单价口径 = 源自源表·未复算（copied_from_source），不与 REAL(2004) 混列")
    for d in detail:
        print("  %-10s 含量=%-8s 单价等级=%s 单价=%s %s"
              % (d["quota"], d["content"], d["grade"], d["unit_price"] or "—", d["reason"]))
    return 0


def cmd_apply_conv(a):
    spec = importlib.util.spec_from_file_location(
        "conv_selector", os.path.join(WS, "tools", "engine", "conv_selector.py"))
    cs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cs)
    sel = cs.ConvSelector()
    con = _db(a.dir)
    _ensure_edit_schema(con)
    row = con.execute("select id,code from boq_item where code=? or code like ?",
                      (a.code, a.code + "%")).fetchone()
    if not row:
        raise SystemExit("清单不存在：%s" % a.code)
    res = sel.list_available(a.series, a.book, a.quota)
    if not res["count"]:
        print("NO_STD_CONV：%s" % res.get("note", "该定额无直连标准换算"))
        print("  （仍可手工换算，但须留 basis_file）")
        _op_json(ok=False, action="apply-conv", item=row["code"], quota=a.quota,
                 reason="NO_STD_CONV", note=res.get("note", ""))
        con.close()
        return 4
    rule = None
    for r in res["rules"]:
        if not a.rule_uid or r["rule_uid"] == a.rule_uid:
            rule = r
            break
    if rule is None:
        print("未找到 rule_uid=%s（可用：%s）"
              % (a.rule_uid, "; ".join(r["rule_uid"] for r in res["rules"])))
        _op_json(ok=False, action="apply-conv", item=row["code"], quota=a.quota,
                 reason="RULE_NOT_FOUND", rule_uid=a.rule_uid,
                 available=[r["rule_uid"] for r in res["rules"]])
        con.close()
        return 4
    basis = a.basis or ("conv:" + rule["rule_uid"])
    con.execute("""insert into conversion_instance(item_id,cv_id,quota_code,status,rule_uid,
        rule_desc,target,coef,basis_file,link_source,created_at)
        values(?,?,?,?,?,?,?,?,?,?,datetime('now'))""",
                (row["id"], "RULE", a.quota, "draft（待单价重算）", rule["rule_uid"],
                 rule["desc"], rule["target"], float(rule["coef"] or 0), basis, "DIRECT"))
    _sub = con.execute("select content from boq_subitem where item_id=? and quota_code=?"
                       " order by id limit 1", (row["id"], a.quota)).fetchone()
    _content = _sub["content"] if _sub else None
    _qty = con.execute("select qty from boq_item where id=?", (row["id"],)).fetchone()["qty"]
    _new_id = con.execute("select max(id) from conversion_instance where item_id=?",
                          (row["id"],)).fetchone()[0]
    _comps = [(a.quota, _content)] if _content is not None else []
    _cons_chk, _ = quota_lib.consumption(str(a.quota))
    _has_target = bool(_cons_chk) and any(c["kind"] == rule["target"] for c in _cons_chk)
    _b = _engine_amount_ex(con, row["id"], _qty, _comps, exclude_cv_id=_new_id)
    _a = _engine_amount_ex(con, row["id"], _qty, _comps)
    if not _has_target:
        _imp = _impact(row["code"], _b, _a,
                       "n/a（该定额无目标费用项，换算不适用）", "unrecorded",
                       note="该定额无 %s 项：换算不适用，单价按原值（不是记不到金额）"
                            % rule["target"],
                       reason_code="NO_X_ITEM")
    elif _b is None or _a is None:
        _imp = _impact(row["code"], _b, _a,
                       "engine_recalc（缺基价，无法算前后）", "unrecorded",
                       note="定额基价取不到：换算无法算前后金额",
                       reason_code="NO_BASE")
    else:
        _imp = _impact(row["code"], _b, _a,
                       "engine_recalc（换算系数 × 目标费用项后由 unit_price 计费）",
                       "recorded")
    log_id = _oplog(con, "apply-conv", row["code"],
           {"quota": a.quota, "rule_uid": rule["rule_uid"], "coef": rule["coef"],
            "target": rule["target"], "basis": basis, "impact": _imp},
           "draft（待单价重算）")
    con.commit()
    con.close()
    _op_json(ok=True, action="apply-conv", item=row["code"], item_id=row["id"],
             quota=a.quota, rule_uid=rule["rule_uid"], desc=rule["desc"],
             target=rule["target"], coef=rule["coef"], basis=basis,
             status="draft（待单价重算）", log_id=log_id,
             impact=_imp, reason_code=_imp.get("reason_code"),
             delta_amount=_imp.get("delta_amount"))
    print("OK apply-conv item=%s quota=%s rule=%s 系数=%s 状态=draft（待单价重算）"
          % (row["code"], a.quota, rule["desc"], rule["coef"]))
    return 0


def cmd_oplog(a):
    con = _db(a.dir)
    _ensure_edit_schema(con)
    rows = con.execute("select * from operation_log order by id desc limit ?", (a.limit,)).fetchall()
    con.close()
    if not rows:
        print("（无编辑记录）")
    for r in rows:
        print("%-19s %-16s %-14s %-30s %s" % (r["ts"], r["action"], r["target"],
                                              r["result"], r["payload"][:60]))
    return 0


def cmd_audit_diff(a):
    con = _db(a.dir)
    if "audit_diff" not in _tables(con):
        raise SystemExit("该项目不是真实审核项目（无 audit_diff 表）")
    rows = con.execute("select * from audit_diff order by diff_amount").fetchall()
    ver = {r["ver"]: r for r in con.execute("select * from version_info")}
    total1 = con.execute("select sum(amount) from boq_item_version where ver='v1' and kind='分部分项'").fetchone()[0]
    total2 = con.execute("select sum(amount) from boq_item_version where ver='v2' and kind='分部分项'").fetchone()[0]
    s = sum((r["diff_amount"] or 0) for r in rows)
    n_null = sum(1 for r in rows if r["diff_amount"] is None)
    print("审减对比：清单行=%d 送审分部分项=%s 审定分部分项=%s 审减合计=%s%s"
          % (len(rows), total1, total2, round(s, 2),
             "（WARN %d 行审减额为空的未进合计）" % n_null if n_null else ""))
    for v in ver.values():
        print("  %-3s %-18s %s" % (v["ver"], v["label"], v["total"]))
    print("%-14s %-26s %12s %12s %12s %8s %-16s" % ("编码", "名称", "送审合价", "审定合价",
                                                    "审减额", "审减率%", "原因"))
    for r in rows[:a.limit]:
        print("%-14s %-26s %12.2f %12.2f %12.2f %8s %-16s"
              % (r["code"], (r["name"] or "")[:26], r["amount1"] or 0, r["amount2"] or 0,
                 r["diff_amount"] or 0,
                 ("%.2f" % r["diff_rate"]) if r["diff_rate"] is not None else "",
                 r["reason_code"]))
    if a.json:
        print(json.dumps([dict(r) for r in rows], ensure_ascii=False))
    con.close()
    return 0


def cmd_conv_list(a):
    """选中定额 → 列出可用标准换算（conv_norm_link_v2 直连，只读 gld.sqlite）。"""
    spec = importlib.util.spec_from_file_location(
        "conv_selector", os.path.join(WS, "tools", "engine", "conv_selector.py"))
    cs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cs)
    sel = cs.ConvSelector()
    if a.stats:
        s = sel.stats()
        print("规则：已关联 %d / 未关联 %d / 合计 %d（%.2f%%）"
              % (s["rules_linked"], s["rules_unlinked"], s["rules_total"], s["rate_pct"]))
        print("注：报比例须同句注明「语义抽验 20 对通过、17 条未关联」")
        return 0
    res = sel.list_available(a.series, a.book, a.code)
    print("定额 %s %s（子目内部ID=%s）" % (res["code"], res.get("name", ""), res["sub_id"]))
    if not res["count"]:
        print("  %s" % res.get("note", "NO_STD_CONV"))
    for i, r in enumerate(res["rules"], 1):
        print("  %d) %s" % (i, r["desc"]))
        print("     作用对象=%s  系数=%s  回原文=%s" % (r["target"], r["coef"], r["rule_uid"]))
    return 0


def main():
    ap = argparse.ArgumentParser(prog="jxjia", description="江西计价引擎 CLI（MVP）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init"); p.add_argument("--dir", required=True)
    p.add_argument("--classification", default="",
                   help="登记口径判定第 3 级证据（如 sjms-04/06、JiangXi2004）；不填=未登记")
    p.add_argument("--name", default="未命名工程")
    p.add_argument("--boq", default="2013", choices=["2013", "2024"])
    p.add_argument("--tax", default="一般", choices=["一般", "简易"])
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("confirm-tax",
                       help="人工确认计税方式（一般/简易）+ 依据；未确认不得导出电子标书/审定报表")
    p.add_argument("--dir", required=True)
    p.add_argument("--tax", required=True, choices=["一般", "简易"])
    p.add_argument("--basis", required=True, help="合同条款或工程所在地")
    p.add_argument("--by", default="manual", help="确认人")
    p.set_defaults(func=cmd_confirm_tax)

    p = sub.add_parser("import-csv"); p.add_argument("--dir", required=True)
    p.add_argument("--csv", required=True); p.set_defaults(func=cmd_import)

    p = sub.add_parser("import-boq-xlsx", help="导入广联达导出 Excel/GBQ4 导出件（清单表）")
    p.add_argument("--dir", required=True)
    p.add_argument("--xlsx", dest="xlsx", help="源文件（.xlsx 或 GBQ4 导出的 .xls）")
    p.add_argument("--file", dest="xlsx", help="--xlsx 的别名，便于按输入类型书写")
    p.add_argument("--fmt", default="xlsx", choices=["xlsx", "gbq-xls"],
                   help="xlsx=广联达报表；gbq-xls=GBQ4 导出的 BIFF8 .xls（零依赖自研解析）")
    p.set_defaults(func=cmd_import_boq_xlsx)

    p = sub.add_parser("add-quota"); p.add_argument("--dir", required=True)
    p.add_argument("--code", required=True); p.add_argument("--quota", required=True)
    p.add_argument("--content", default="1"); p.set_defaults(func=cmd_add_quota)

    p = sub.add_parser("convert"); p.add_argument("--dir", required=True)
    p.add_argument("--code", required=True); p.add_argument("--cv", required=True)
    p.set_defaults(func=cmd_convert)

    p = sub.add_parser("fee"); p.add_argument("--dir", required=True)
    p.add_argument("--regime", default="2013",
                   choices=["2013", "2013j", "2017", "2024", "2024j"])
    p.add_argument("--mode", default="auto", choices=["auto", "direct", "composed", "quota"],
                   help="auto=有清单价(ref_price/ref_amount)一律直价、否则定额组价；"
                        "direct=直价计费（审核稿）；composed/quota=强制定额组价（有清单价时打 WARN）")
    p.set_defaults(func=cmd_fee)

    p = sub.add_parser("report"); p.add_argument("--dir", required=True)
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("export-xml"); p.add_argument("--dir", required=True)
    p.add_argument("--version", default="V3.5", choices=["V3.5", "V4.0"])
    p.add_argument("--demo", action="store_true",
                   help="显式演示：生成固定合成样例 XML（文件名带「演示合成」，非交付件）")
    p.set_defaults(func=cmd_export_xml)

    p = sub.add_parser("export-pack", help="一键导出包（可选用哪些表）")
    p.add_argument("--dir", required=True); p.add_argument("--out", default="")
    p.add_argument("--sheets", default="清单,组价方案,体检,取费依据",
                   help="逗号分隔：清单,组价方案,体检,取费依据")
    p.add_argument("--profession", default="建筑工程")
    p.set_defaults(func=cmd_export_pack)

    p = sub.add_parser("plan-price", help="组价方案：同码历史套法 → 直接费")
    p.add_argument("--code", required=True); p.add_argument("--limit", type=int, default=5)
    p.set_defaults(func=cmd_plan_price)

    p = sub.add_parser("attach-quota", help="把推荐定额写入某清单（人工确认后执行）")
    p.add_argument("--dir", required=True); p.add_argument("--code", required=True)
    p.add_argument("--quota", required=True); p.add_argument("--content", type=float, default=1.0)
    p.set_defaults(func=cmd_attach_quota)

    p = sub.add_parser("ocr-stats", help="定额书 OCR 数据概况（按书/册）")
    p.set_defaults(func=cmd_ocr_stats)

    p = sub.add_parser("plan-suggest", help="无历史套法时按定额库推荐候选（推荐·待确认）")
    p.add_argument("--code", required=True); p.add_argument("--name", required=True)
    p.add_argument("--feature", default=""); p.add_argument("--unit", default="")
    p.add_argument("--k", type=int, default=5)
    p.add_argument("--edition", default="", help="限定版次，如 2006 / 2023（园林）")
    p.set_defaults(func=cmd_plan_suggest)

    p = sub.add_parser("plan-gap", help="组价缺口清单（按章列出无历史套法的标准编码）")
    p.set_defaults(func=cmd_plan_gap)

    p = sub.add_parser("fee-trace", help="取费追溯（基数×费率=金额）")
    p.add_argument("--dir", required=True); p.add_argument("--profession", default="建筑工程")
    p.set_defaults(func=cmd_fee_trace)

    p = sub.add_parser("fee-coverage", help="官方费用构成 vs 本项目费率键 对齐检查")
    p.add_argument("--profession", default="建筑工程"); p.set_defaults(func=cmd_fee_coverage)

    p = sub.add_parser("boq-check", help="清单体检（五要素+量价交叉）")
    p.add_argument("--dir", required=True); p.add_argument("--limit", type=int, default=20)
    p.set_defaults(func=cmd_boq_check)

    p = sub.add_parser("suggest-quota", help="参考库套定额建议（清单→历史定额子目）")
    p.add_argument("--code", required=True); p.add_argument("--name", default="")
    p.add_argument("--feature", default=""); p.add_argument("--limit", type=int, default=5)
    p.set_defaults(func=cmd_suggest_quota)

    p = sub.add_parser("audit-2017", help="2017 口径送审 vs 审定审减对比（同一基价法）")
    p.add_argument("--send", required=True); p.add_argument("--audit", required=True)
    p.add_argument("--limit", type=int, default=50); p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_audit_2017)

    p = sub.add_parser("audit-diff", help="真实项目：送审 vs 审定 审减对比")
    p.add_argument("--dir", required=True); p.add_argument("--limit", type=int, default=200)
    p.add_argument("--json", action="store_true"); p.set_defaults(func=cmd_audit_diff)

    p = sub.add_parser("price-grade", help="按定额编号查单价数据等级（REAL/PENDING）")
    p.add_argument("--quota", required=True); p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_price_grade)

    p = sub.add_parser("set-composition", help="P6.3 编辑：改清单组价（定额:含量）")
    p.add_argument("--dir", required=True); p.add_argument("--code", required=True)
    p.add_argument("--comps", required=True)
    p.set_defaults(func=cmd_set_composition)

    p = sub.add_parser("apply-conv", help="P6.3 编辑：给清单选一条标准换算（落 rule_uid）")
    p.add_argument("--dir", required=True); p.add_argument("--code", required=True)
    p.add_argument("--quota", required=True); p.add_argument("--rule-uid", default="")
    p.add_argument("--basis", default="")
    p.add_argument("--series", default="江西2017序列定额"); p.add_argument("--book", default="")
    p.set_defaults(func=cmd_apply_conv)

    p = sub.add_parser("oplog", help="P6.3：编辑操作日志")
    p.add_argument("--dir", required=True); p.add_argument("--limit", type=int, default=20)
    p.set_defaults(func=cmd_oplog)

    p = sub.add_parser("revoke-edit", help="P6.3：撤销换算/组价（留痕）")
    p.add_argument("--dir", required=True); p.add_argument("--kind", choices=["conv", "composition"])
    p.add_argument("--id", type=int, default=None); p.add_argument("--code", default="")
    p.set_defaults(func=cmd_revoke)

    p = sub.add_parser("replay-edit", help="P6.3：按操作日志重放一次编辑")
    p.add_argument("--dir", required=True); p.add_argument("--id", type=int, required=True)
    p.set_defaults(func=cmd_replay)

    p = sub.add_parser("editlog", help="P6.3：编辑日志（JSON 可读）")
    p.add_argument("--dir", required=True); p.add_argument("--limit", type=int, default=30)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_editlog)

    p = sub.add_parser("status"); p.add_argument("--dir", required=True)
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("conv-list", help="选中定额 → 列出可用标准换算（v2 直连）")
    p.add_argument("--code", default="", help="定额编号，如 9-14 / C6-2698")
    p.add_argument("--series", default="江西2017序列定额")
    p.add_argument("--book", default="", help="册名关键字，如 房屋修缮 / 安装 / 市政")
    p.add_argument("--stats", action="store_true", help="只打印关联统计")
    p.set_defaults(func=cmd_conv_list)

    a = ap.parse_args()
    # 退出码契约（Chief 2026-11-16 18:13）：0=成功 ｜ 1=业务拒出 ｜ 2=用法或输入错误。
    # `raise SystemExit("一句话")` 的退出码**恒为 1**（非 int 参数一律 1），于是「项目不存在」
    # 「参数取值错」「文件不存在」这些输入错误全被归成了业务拒出，调用方分不出「没数据」与「参数错」。
    # 这里统一把「字符串参数」归 2；真正的业务拒出（缺源/计税未确认/门禁不过）由代码显式 SystemExit(1)。
    try:
        return a.func(a)
    except SystemExit as e:
        if e.code is not None and not isinstance(e.code, int):
            print(e.code, file=sys.stderr)
            return 2
        raise


if __name__ == "__main__":
    sys.exit(main())
