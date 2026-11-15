# -*- coding: utf-8 -*-
"""单期追加入库（分层口径）：把某期 CSV 写进 info_price.sqlite，不动其它期。
- 新增列（若缺）：info_price.unit_status / level / price_scope；info_issue.rows_verified / rows_unverified / source / leak_pages
- 幂等：先删该期旧行再插入
- 口径：unit_status=VERIFIED → level=1；UNVERIFIED → level=0（不进任何统计分母）
        price_scope：city=全省 → PROVINCE_全省；city=景德镇 → CITY_景德镇；其它市/县区 → CITY_其他
用法：python ingest_issue.py 2021-06 out\信息价\csv_2021\2021-06.v10.csv [--db ...] [--leak 40,41]
"""
import argparse, csv, os, re, shutil, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")


def scope(city, parent=""):
    """四档口径：CITY_市本级 / COUNTY_县区 / PROVINCE_全省 / UNKNOWN（见 city_scope.py）。"""
    try:
        from city_scope import norm_city
        s, _p = norm_city(city, parent)
        return s
    except Exception:
        c = (city or "").strip()
        if c in ("全省", "省", ""):
            return "PROVINCE_全省"
        if c.startswith("景德镇"):
            return "CITY_市本级"
        return "CITY_其他"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("issue")
    ap.add_argument("csvp")
    ap.add_argument("--db", default=DB)
    ap.add_argument("--leak", default="")
    a = ap.parse_args()
    csvp = a.csvp if os.path.isabs(a.csvp) else os.path.join(WS, a.csvp)
    bak = a.db + ".bak_%s" % a.issue.replace("-", "")
    if not os.path.exists(bak):
        shutil.copy2(a.db, bak)
        print("备份 →", bak)
    con = sqlite3.connect(a.db)
    cur = con.cursor()
    cols = {r[1] for r in cur.execute("pragma table_info(info_price)")}
    for cname, ctype in (("unit_status", "text"), ("level", "integer"), ("price_scope", "text"),
                         ("city_parent", "text"), ("unit_src", "text")):
        if cname not in cols:
            cur.execute("alter table info_price add column %s %s" % (cname, ctype))
    icols = {r[1] for r in cur.execute("pragma table_info(info_issue)")}
    for cname, ctype in (("rows_verified", "integer"), ("rows_unverified", "integer"),
                         ("source", "text"), ("leak_pages", "text"),
                         ("city_mismatch", "integer"), ("spec_missing_rate", "real"),
                         ("spec_empty_by_source", "integer"), ("rows_dedup", "integer")):
        if cname not in icols:
            cur.execute("alter table info_issue add column %s %s" % (cname, ctype))
    cur.execute("delete from info_price where issue=?", (a.issue,))
    cur.execute("delete from info_issue where issue=?", (a.issue,))
    n = nv = 0
    miss_spec = 0
    seen = set()
    with open(csvp, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            try:
                price = float(r["价格"]) if r.get("价格") else None
            except ValueError:
                price = None
            us = r.get("单位状态") or ("VERIFIED" if r.get("单位") else "UNVERIFIED")
            if not (r.get("规格型号") or "").strip():
                miss_spec += 1
            seen.add((r.get("材料名称", ""), r.get("规格型号", ""), r.get("单位", ""), r.get("城市", "")))
            cur.execute("""insert into info_price(issue,year,month,page,seq,name,spec,unit,city,price,tax,src_pdf,unit_status,level,price_scope,city_parent,unit_src)
                           values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (a.issue, r.get("年", ""), r.get("月", ""), int(r.get("页码") or 0),
                         r.get("序号", ""), r.get("材料名称", ""), r.get("规格型号", ""),
                         r.get("单位", ""), r.get("城市", ""), price, r.get("税率", ""),
                         r.get("来源PDF", ""), us, 1 if us.startswith("VERIFIED") else 0,
                         scope(r.get("城市", ""), r.get("城市上级", "")),
                         r.get("城市上级", ""), "OCR原图"))
            n += 1
            if not us.startswith("VERIFIED"):
                nv += 1
    # gate.json 里的城市不一致数（没有则 0）
    mismatch = 0
    gj = os.path.join(WS, "out", "信息价", "_gate", a.issue, "gate.json")
    if os.path.exists(gj):
        try:
            import json as _j
            mismatch = len(_j.load(open(gj, encoding="utf-8")).get("city_mismatch", []) or [])
        except Exception:
            mismatch = 0
    cur.execute("""insert into info_issue(issue,year,month,rows,file,rows_verified,rows_unverified,source,leak_pages,
                                         city_mismatch,spec_missing_rate,spec_empty_by_source,rows_dedup)
                   values(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (a.issue, a.issue[:4], a.issue[5:7], n, os.path.basename(csvp), n - nv, nv, "ocr2021", a.leak,
                 mismatch, round(miss_spec / n, 4) if n else 0, 0, len(seen)))
    con.commit()
    print("写入 %s：行 %d（VERIFIED %d / UNVERIFIED %d）" % (a.issue, n, n - nv, nv))
    for q, label in (("select count(*) from info_price where issue=?", "info_price 本期"),
                     ("select count(*) from info_price", "info_price 全库"),
                     ("select count(*) from info_issue", "info_issue 全库")):
        print("  %-16s %s" % (label, cur.execute(q, (a.issue,) if "?" in q else ()).fetchone()[0]))
    print("  level 分布：", cur.execute("select level, count(*) from info_price where issue=? group by level", (a.issue,)).fetchall())
    print("  scope 分布：", cur.execute("select price_scope, count(*) from info_price where issue=? group by price_scope", (a.issue,)).fetchall())
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
