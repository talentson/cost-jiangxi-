# -*- coding: utf-8 -*-
"""清单→定额子目→含量→换算 导入管道（A05/A06/A08b 的数据前提）。

数据侧交付物（CSV，UTF-8，首行表头）：
  item_code, quota_code, content[, price_grade, unit_price, price_src,
                                 cv_rule, cv_desc, cv_coef, cv_basis]
  - item_code：project.db `boq_item.code`（12 位国标码 / 04B00x 补充码）；
  - quota_code：定额子目编号（如 `D1-1`、`2-3`）；
  - content：含量（每 1 单位清单的定额量），必须 > 0；
  - 可选 price_grade：REAL/SRC_COPIED/PENDING（2004 序列真单价等级，2017 不填）；
  - 可选换算：cv_rule（规则 ID/rule_uid）、cv_coef（系数）、cv_desc、cv_basis（依据文件）。
表头兼容中文别名：清单编码/项目编码→item_code，定额编号/子目编码→quota_code，含量→content，
换算规则/cv_rule、系数/coef、依据/basis 等同义列。

行为：
  - 默认**原子导入**：任一行校验失败 → 不写库、exit 1，打印逐行原因；
  - 校验：项目库存在、item_code 在 boq_item 中、quota_code 非空、content>0、同 (item,quota) 不重复；
    换算行要求同 (item,quota) 有子目行（避免孤儿换算）；
  - 写库只动 `boq_subitem` / `conversion_instance`，**不写 fee_result、不改清单金额**；
  - `--dry-run` 只校验不写；`--json` 输出报告。
  - 幂等：同 (item_id,quota_code) 覆盖更新（updated_at）。

复现：python tools\\import\\import_boq_subitem.py --dir <项目> --csv <文件> [--dry-run] [--json 路径]
退出码：0=成功；1=校验失败（未写库）；2=用法/项目库错误。
"""
import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime

ALIASES = {
    "item_code": ("item_code", "清单编码", "清单项目编码", "项目编码"),
    "quota_code": ("quota_code", "定额编号", "子目编码", "定额子目"),
    "content": ("content", "含量", "定额含量", "子目工程量"),
    "price_grade": ("price_grade", "价格等级"),
    "unit_price": ("unit_price", "定额单价", "子目单价"),
    "price_src": ("price_src", "价格来源"),
    "cv_rule": ("cv_rule", "换算规则", "rule_uid", "换算id"),
    "cv_desc": ("cv_desc", "换算说明", "规则说明"),
    "cv_coef": ("cv_coef", "系数", "coef"),
    "cv_basis": ("cv_basis", "依据", "换算依据", "basis"),
}


def norm(s):
    return (s or "").strip().replace("\ufeff", "").replace(" ", "")


def col_map(header):
    got = {}
    for i, h in enumerate(header):
        hh = norm(h).lower()
        if not hh:
            continue
        for key, names in ALIASES.items():
            if key in got:
                continue
            if hh == key or hh in [norm(n).lower() for n in names]:
                got[key] = i
    return got


def read_csv(path):
    import csv
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    if not rows:
        return [], {}
    cols = col_map(rows[0])
    out = []
    for ri, row in enumerate(rows[1:], 2):
        if not any(norm(x) for x in row):
            continue
        rec = {"row": ri}
        for key, i in cols.items():
            rec[key] = norm(row[i]) if i < len(row) else ""
        out.append(rec)
    return out, cols


def main():
    ap = argparse.ArgumentParser(description="清单→定额子目→含量→换算 导入")
    ap.add_argument("--dir", required=True)
    ap.add_argument("--csv", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--json", default=None)
    a = ap.parse_args()

    db = os.path.join(a.dir, "project.db")
    if not os.path.exists(db):
        print("ERROR 缺 %s（先 init / import-boq-xlsx）" % db, file=sys.stderr)
        return 2
    if not os.path.exists(a.csv):
        print("ERROR 缺 CSV：%s" % a.csv, file=sys.stderr)
        return 2
    rows, cols = read_csv(a.csv)
    for need in ("item_code", "quota_code", "content"):
        if need not in cols:
            print("ERROR 表头缺列 %s（当前识别：%s）" % (need, sorted(cols)), file=sys.stderr)
            return 2
    if not rows:
        print("ERROR CSV 无数据行", file=sys.stderr)
        return 2

    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    item = {r["code"]: r["id"] for r in con.execute("select id,code from boq_item")}
    sub_cols = {r[1] for r in con.execute("PRAGMA table_info(boq_subitem)")}
    cv_cols = {r[1] for r in con.execute("PRAGMA table_info(conversion_instance)")}

    subs, cvs, bad, seen = [], [], [], set()
    for r in rows:
        code, quota, content = r.get("item_code", ""), r.get("quota_code", ""), r.get("content", "")
        errs = []
        if code not in item:
            errs.append("清单编码不在 boq_item：%s" % code)
        if not quota:
            errs.append("quota_code 为空")
        try:
            c = float(content)
            if c <= 0:
                errs.append("content<=0（%s）" % content)
        except ValueError:
            c = None
            errs.append("content 非数字（%s）" % content)
        key = (code, quota)
        if key in seen:
            errs.append("重复行 (item,quota)=%s,%s" % key)
        seen.add(key)
        cv = (r.get("cv_rule") or "").strip()
        if errs:
            bad.append({"row": r["row"], "item_code": code, "quota_code": quota, "错误": "；".join(errs)})
            continue
        rec = {"row": r["row"], "item_id": item[code], "item_code": code,
               "quota_code": quota, "content": c}
        for k in ("price_grade", "unit_price", "price_src"):
            if r.get(k):
                rec[k] = r[k]
        subs.append(rec)
        if cv:
            cvs.append({"row": r["row"], "item_id": item[code], "item_code": code,
                        "quota_code": quota, "cv_rule": cv,
                        "cv_desc": r.get("cv_desc", ""), "cv_coef": r.get("cv_coef", ""),
                        "cv_basis": r.get("cv_basis", "")})
    # 换算行必须有对应子目行
    sub_keys = {(x["item_id"], x["quota_code"]) for x in subs}
    for c in cvs:
        if (c["item_id"], c["quota_code"]) not in sub_keys:
            bad.append({"row": c["row"], "item_code": c["item_code"],
                        "quota_code": c["quota_code"], "错误": "换算行无对应子目行"})

    report = {"csv": os.path.abspath(a.csv), "项目库": os.path.abspath(db),
              "子目行": len(subs), "换算行": len(cvs), "拒绝": bad,
              "状态": "DRY_RUN" if a.dry_run else ("FAIL" if bad else "IMPORTED")}
    if bad:
        print("BOQ_SUBITEM_IMPORT=FAIL 拒绝 %d 行（未写库）：" % len(bad))
        for b in bad[:20]:
            print("  row=%s %s/%s：%s" % (b["row"], b["item_code"], b["quota_code"], b["错误"]))
        if a.json:
            json.dump(report, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        con.close()
        return 1

    if not a.dry_run:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for s in subs:
            cols_, vals = ["item_id", "quota_code", "content"], [s["item_id"], s["quota_code"], s["content"]]
            for k in ("price_grade", "unit_price", "price_src"):
                if k in s and k in sub_cols:
                    cols_.append(k)
                    vals.append(s[k])
            if "updated_at" in sub_cols:
                cols_.append("updated_at")
                vals.append(now)
            con.execute("insert or replace into boq_subitem(%s) values(%s)" % (
                ",".join(cols_), ",".join("?" * len(vals))), vals)
        for c in cvs:
            cols_, vals = (["item_id", "cv_id", "quota_code", "status"],
                           [c["item_id"], c["cv_rule"], c["quota_code"], "active"])
            if "rule_uid" in cv_cols:
                cols_.append("rule_uid")
                vals.append(c["cv_rule"])
            if "rule_desc" in cv_cols:
                cols_.append("rule_desc")
                vals.append(c["cv_desc"])
            if "coef" in cv_cols and c["cv_coef"]:
                try:
                    cols_.append("coef")
                    vals.append(float(c["cv_coef"]))
                except ValueError:
                    pass
            if "basis_file" in cv_cols:
                cols_.append("basis_file")
                vals.append(c["cv_basis"])
            if "created_at" in cv_cols:
                cols_.append("created_at")
                vals.append(now)
            # 幂等：同 (item,quota,rule) 先删旧实例再插（表无唯一约束）
            con.execute("delete from conversion_instance where item_id=? and quota_code=?"
                        " and cv_id=?", (c["item_id"], c["quota_code"], c["cv_rule"]))
            con.execute("insert into conversion_instance(%s) values(%s)" % (
                ",".join(cols_), ",".join("?" * len(vals))), vals)
        con.commit()
    n_sub = con.execute("select count(*) from boq_subitem").fetchone()[0]
    n_cv = con.execute("select count(*) from conversion_instance").fetchone()[0]
    con.close()
    report["库内子目行"] = n_sub
    report["库内换算行"] = n_cv
    print("BOQ_SUBITEM_IMPORT=%s 子目 %d 行 / 换算 %d 行；库内合计 子目 %d / 换算 %d" % (
        "DRY_RUN" if a.dry_run else "PASS", len(subs), len(cvs), n_sub, n_cv))
    if a.json:
        json.dump(report, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
