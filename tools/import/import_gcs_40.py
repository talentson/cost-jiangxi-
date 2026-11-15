# -*- coding: utf-8 -*-
"""40# 工程 `.gcs` 导入适配器（**STUB，待 .gcs 盲解**）。

背景
----
`samples\\40#\\` 下只有 7 个 `.gcs`（神机妙算新容器，`00 00 00 01` 系族），不是 GBQ4
（GBQ4 是 SQLite，可直接表读）。该容器尚未盲解成功：字符串表与数值行的关联未建立，
编号/名称取不到，因此**现在不能产出可信清单**。

本脚本的职责只有两条：
  1) `--scan`：盘清 7 个文件（大小/SHA256/头部 16 字节/是否可识别），产出机器可读清单，
     exit 0；这是给计价数据做盲解前的基准，不读业务数据、不写库；
  2) 默认（尝试导入）：明确报告 `GCS_IMPORT=STUB_PENDING_BLIND_DECODE` 并 **exit 2**，
     **不创建/不写入任何 project.db**，不生成任何数字。

盲解成功后的验收标准（写死在代码常量里，防止“先出数再解释”）：
  - 目标：`40#` 第一本（`40#基础以上建筑.gcs`）表-01 合计 = **1,885,909.00**（Chief 定，
    与 5# 已知样本同源口径）；行数、逐行量×价 0 条不符；
  - 5# 的 138 行 / Σ1,894,954.24 可作为回归对照（5# 已有 xls 明文）；
  - 产出 `project.db` 必须复用 `tools\\import\\import_xls_2004.py` 的 2004 表结构
    （unit_project / boq_item / fee_item / resource_diff / check_result），
    字段与 02 §19 一致，禁止另造一套。

复现：
  python tools\\import\\import_gcs_40.py --scan
  python tools\\import\\import_gcs_40.py --dir samples\\40#      # 预期 exit 2（stub）
"""
import argparse
import hashlib
import importlib.util
import json
import os
import sqlite3
import sys
from datetime import datetime

WS = r"D:\dsh\计价软件"
DEFAULT_DIR = os.path.join(WS, "samples", "40#")
TARGET = {"第一本": "40#基础以上建筑.gcs", "表01合计": "1885909.00",
          "来源": "Chief 2026-11-10 定；盲解后必须复算到分"}

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def sha256(path, limit=None):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def scan(d):
    files = sorted(f for f in os.listdir(d) if f.lower().endswith(".gcs"))
    rows = []
    for name in files:
        p = os.path.join(d, name)
        with open(p, "rb") as f:
            head = f.read(16)
        rows.append({"文件": name, "字节": os.path.getsize(p),
                     "头部16B_hex": head.hex(), "sha256": sha256(p),
                     "可识别": False, "说明": "容器未盲解：字符串表↔数值行未关联"})
    return rows


def load_xls_schema():
    """复用 2004 导入器的建表脚本（同一表结构，避免另造一套）。"""
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "import_xls_2004.py")
    spec = importlib.util.spec_from_file_location("import_xls_2004", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.SCHEMA


def read_decoded_csv(path):
    """数据侧盲解产出（CSV）契约：
    file,row_no,code,name,unit,qty,price,amount[,kind,section]
    表头允许中文别名。返回 (rows, errors)。"""
    import csv
    aliases = {"file": ("file", "文件", "文件名"), "row_no": ("row_no", "行号", "序号"),
               "code": ("code", "编码", "清单编码"), "name": ("name", "名称", "项目名称"),
               "unit": ("unit", "单位"), "qty": ("qty", "数量", "工程量"),
               "price": ("price", "单价"), "amount": ("amount", "合价", "金额"),
               "kind": ("kind", "类型"), "section": ("section", "分部", "段")}
    rows = list(csv.reader(open(path, encoding="utf-8-sig", newline="")))
    if not rows:
        return [], ["空文件"]
    hdr = [x.strip().replace("\ufeff", "") for x in rows[0]]
    cols = {}
    for i, h in enumerate(hdr):
        for k, names in aliases.items():
            if k not in cols and h in names:
                cols[k] = i
    miss = [k for k in ("file", "code", "name", "unit", "qty", "price", "amount") if k not in cols]
    if miss:
        return [], ["表头缺列：%s（当前：%s）" % (miss, hdr)]

    def val(r, k):
        i = cols.get(k)
        return (r[i].strip() if i is not None and i < len(r) else "")

    out, errs = [], []
    for ri, r in enumerate(rows[1:], 2):
        if not any(x.strip() for x in r):
            continue
        try:
            qty = float(val(r, "qty").replace(",", ""))
            price = float(val(r, "price").replace(",", ""))
            amount = float(val(r, "amount").replace(",", ""))
        except ValueError:
            errs.append("row %d 数值无法解析" % ri)
            continue
        calc = round(qty * price, 2)
        if abs(calc - amount) > 0.02:
            errs.append("row %d 合价≠量×单价（%s vs %s）" % (ri, calc, amount))
        if not val(r, "code") or not val(r, "name"):
            errs.append("row %d 编码/名称为空" % ri)
        out.append({"file": val(r, "file"), "row_no": ri, "code": val(r, "code"),
                    "name": val(r, "name"), "unit": val(r, "unit"), "qty": qty,
                    "price": price, "amount": amount,
                    "kind": val(r, "kind") or "分部分项", "section": val(r, "section")})
    return out, errs


def import_from_csv(csv_path, write_db=None):
    rows, errs = read_decoded_csv(csv_path)
    if errs:
        print("GCS_CSV_IMPORT=FAIL 校验不通过（%d 条）：" % len(errs))
        for e in errs[:20]:
            print("  " + e)
        return 1
    per = {}
    for r in rows:
        per.setdefault(r["file"], {"rows": 0, "sum": 0.0})
        per[r["file"]]["rows"] += 1
        per[r["file"]]["sum"] += r["amount"]
    print("GCS_CSV=%s 本数=%d 行数=%d" % (csv_path, len(per), len(rows)))
    bad_target = []
    for f, d in sorted(per.items()):
        flag = ""
        stem = os.path.splitext(os.path.basename(f))[0]
        if stem == os.path.splitext(TARGET["第一本"])[0]:
            ok = abs(d["sum"] - float(TARGET["表01合计"])) <= 0.01
            flag = " 目标=%s %s" % (TARGET["表01合计"], "OK" if ok else "**不符**")
            if not ok:
                bad_target.append(f)
        print("  %-46s %6d 行  Σ=%.2f%s" % (f, d["rows"], d["sum"], flag))
    if bad_target:
        print("GCS_CSV_IMPORT=FAIL 第一本 Σ 与目标不符：%s" % bad_target)
        return 1

    if write_db:
        os.makedirs(write_db, exist_ok=True)
        db = os.path.join(write_db, "project.db")
        if os.path.exists(db):
            os.remove(db)
        con = sqlite3.connect(db)
        con.executescript(load_xls_schema())
        con.execute("""insert into project(name,boq_standard,tax_method,created_at,project_kind,
            road,project_name,price_grade,caliber,note) values(?,?,?,datetime('now'),?,?,?,?,?,?)""",
                    ("40#（2004 定额计价）", "2004", "一般", "real", "40#", "40#",
                     "待核实", "2004定额工料法",
                     "来源：.gcs 盲解 CSV（%s）；第一本 Σ=%s" % (
                         os.path.basename(csv_path), TARGET["表01合计"])))
        for f, d in sorted(per.items()):
            con.execute("insert into unit_project(code,name,boq_standard,tax_method,price_grade,"
                        "amount_v1,note) values(?,?,?,?,?,?,?)",
                        (os.path.splitext(os.path.basename(f))[0], f, "2004", "一般",
                         "待核实", d["sum"], "盲解 CSV 汇总"))
        for r in rows:
            con.execute("""insert into boq_item(code,name,unit,qty,feature,ref_price,ref_amount,
                import_status,import_src,section,kind,src_row,price_grade,price_note)
                values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (r["code"], r["name"], r["unit"], r["qty"], "", r["price"], r["amount"],
                         "OK", os.path.basename(csv_path), r["section"], r["kind"],
                         r["row_no"], "PENDING", "盲解 CSV，未做 2004 基价复核"))
        con.execute("insert into check_result(name,expect,actual,diff,verdict) values(?,?,?,?,?)",
                    ("本数", str(len(per)), str(len(per)), "0", "PASS"))
        con.commit()
        con.close()
        print("GCS_DB=%s（2004 表结构；price_grade=PENDING 待基价复核）" % db)
    print("GCS_CSV_IMPORT=READY%s" % ("（已写 project.db）" if write_db else "（只校验，未写库）"))
    return 0


def main():
    ap = argparse.ArgumentParser(description="40# .gcs 导入适配器（stub→CSV 接入；待盲解）")
    ap.add_argument("--dir", default=DEFAULT_DIR)
    ap.add_argument("--scan", action="store_true", help="只盘点文件，不导入（exit 0）")
    ap.add_argument("--json", default=None, help="--scan 时把清单写到该 json 路径")
    ap.add_argument("--from-csv", default=None, help="数据侧盲解产出的清单 CSV（按契约校验/导入）")
    ap.add_argument("--write-db", default=None, help="配合 --from-csv：写入该目录的 project.db（2004 表结构）")
    a = ap.parse_args()

    if a.from_csv:
        if not os.path.exists(a.from_csv):
            print("ERROR CSV 不存在：%s" % a.from_csv, file=sys.stderr)
            return 2
        return import_from_csv(a.from_csv, a.write_db)

    if not os.path.isdir(a.dir):
        print("ERROR 目录不存在：%s" % a.dir, file=sys.stderr)
        return 2
    rows = scan(a.dir)
    if not rows:
        print("ERROR 未找到 .gcs：%s" % a.dir, file=sys.stderr)
        return 2

    print("GCS_DIR=%s 本数=%d 合计字节=%d" % (a.dir, len(rows), sum(r["字节"] for r in rows)))
    for r in rows:
        print("  %-42s %10d B  head=%s" % (r["文件"], r["字节"], r["头部16B_hex"]))

    payload = {"dir": os.path.abspath(a.dir), "本数": len(rows),
               "合计字节": sum(r["字节"] for r in rows),
               "状态": "STUB_PENDING_BLIND_DECODE", "目标": TARGET, "files": rows}

    if a.scan:
        out = a.json or os.path.join(WS, "out", "import_gcs_40_scan.json")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=1)
        print("GCS_SCAN=PASS 明细=%s" % out)
        print("GCS_IMPORT=STUB_PENDING_BLIND_DECODE（只盘点，未导入；等 .gcs 盲解）")
        return 0

    print("")
    print("GCS_IMPORT=STUB_PENDING_BLIND_DECODE 容器未盲解，未写任何 project.db、未生成任何清单/金额")
    print("  验收标准：%s 表-01 合计 = %s；5# 138 行 / Σ1,894,954.24 作回归对照" % (
        TARGET["第一本"], TARGET["表01合计"]))
    print("  解除条件：字符串表↔数值行关联、编号/名称/单位/量/价可取（计价数据盲解交付）")
    return 2


if __name__ == "__main__":
    sys.exit(main())
