# -*- coding: utf-8 -*-
"""细查 conv_norm_link 现状：是 6,283 条真关联，还是空表/旧库残留；并找 CSV 侧来源。"""
import json
import os
import sqlite3

ROOT = r"D:\dsh\计价软件"
GLD = os.path.join(ROOT, "out", "gld.sqlite")
rep = {}
con = sqlite3.connect("file:%s?mode=ro" % GLD.replace("\\", "/"), uri=True)
cur = con.cursor()
tabs = [x[0] for x in cur.execute(
    "select name from sqlite_master where type='table' order by name")]
rep["tables"] = {}
for t in tabs:
    try:
        rep["tables"][t] = cur.execute("select count(*) from %s" % t).fetchone()[0]
    except Exception as e:
        rep["tables"][t] = "ERR:%s" % e

cols = [d[1] for d in cur.execute("pragma table_info(conv_norm_link)")]
rep["conv_norm_link_cols"] = cols
rep["notnull"] = {}
for c in cols:
    rep["notnull"][c] = cur.execute(
        "select count(%s) from conv_norm_link" % c).fetchone()[0]
rep["null_norm_rec_id"] = cur.execute(
    "select count(*) from conv_norm_link where norm_rec_id is null").fetchone()[0]
if "reason" in cols:
    rep["reason_dist"] = dict(cur.execute(
        "select reason, count(*) from conv_norm_link group by reason").fetchall())
if "link_status" in cols:
    rep["link_status_dist"] = dict(cur.execute(
        "select link_status, count(*) from conv_norm_link group by link_status").fetchall())
# 有值的行（若存在）抽样
if rep["notnull"].get("norm_rec_id", 0) > 0:
    rep["sample_filled"] = [dict(zip(cols, r)) for r in cur.execute(
        "select * from conv_norm_link where norm_rec_id is not null limit 8")]
con.close()

# table_registry 内容
con = sqlite3.connect("file:%s?mode=ro" % GLD.replace("\\", "/"), uri=True)
cur = con.cursor()
try:
    rc = [d[1] for d in cur.execute("pragma table_info(table_registry)")]
    rep["table_registry"] = [dict(zip(rc, r)) for r in cur.execute("select * from table_registry")]
except Exception as e:
    rep["table_registry"] = "ERR:%s" % e
con.close()

# CSV 侧
cands = []
for base in (os.path.join(ROOT, "out"), os.path.join(ROOT, "out", "engine"),
             os.path.join(ROOT, "out", "换算与组价"), os.path.join(ROOT, "out", "std2024")):
    if not os.path.isdir(base):
        continue
    for fn in os.listdir(base):
        if "conv_norm" in fn.lower() or "换算" in fn:
            p = os.path.join(base, fn)
            cands.append({"path": p, "size": os.path.getsize(p)})
rep["csv_candidates"] = cands
fp = os.path.join(ROOT, "out", "engine", "conv_link_audit2.json")
with open(fp, "w", encoding="utf-8") as f:
    json.dump(rep, f, ensure_ascii=False, indent=1)
print("WROTE", fp)
print("tables:", json.dumps(rep["tables"], ensure_ascii=False))
print("notnull:", json.dumps(rep["notnull"], ensure_ascii=False))
print("reason_dist:", json.dumps(rep.get("reason_dist"), ensure_ascii=False))
print("link_status_dist:", json.dumps(rep.get("link_status_dist"), ensure_ascii=False))
print("registry:", json.dumps(rep["table_registry"], ensure_ascii=False)[:1500])
print("csv:", json.dumps(cands, ensure_ascii=False))
