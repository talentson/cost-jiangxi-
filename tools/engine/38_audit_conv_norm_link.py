# -*- coding: utf-8 -*-
"""复核 conv_norm_link 是不是 sid<->rec_id 数值巧合的产物（只读，不改库）。

判定法：若一条条链是语义关联，sid 与 norm_rec_id 应当独立分布；
若是数值巧合（两条独立自增序撞号），则绝大多数行应满足 sid == norm_rec_id（恒等映射）。
"""
import json
import os
import sqlite3

ROOT = r"D:\dsh\计价软件"
DBS = {
    "gld": os.path.join(ROOT, "out", "gld.sqlite"),
    "jx_v2": os.path.join(ROOT, "out", "engine", "jx_v2.sqlite"),
}
WATCH = (
    "conv_norm_link", "conversion_coverage", "conv_coverage", "coverage_stat",
    "coverage_stat_deprecated", "quota_conversion", "std_conv_struct",
    "conversion_rule", "table_registry",
)
report = {}


def probe(tag, path):
    r = {"path": path, "exists": os.path.exists(path)}
    if not r["exists"]:
        return r
    con = sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)
    cur = con.cursor()
    tabs = [x[0] for x in cur.execute(
        "select name from sqlite_master where type='table' order by name")]
    r["table_count"] = len(tabs)
    r["tables"] = tabs
    r["watched"] = {}
    for t in WATCH:
        if t not in tabs:
            continue
        info = {"rows": cur.execute("select count(*) from %s" % t).fetchone()[0],
                "cols": [d[1] for d in cur.execute("pragma table_info(%s)" % t)]}
        r["watched"][t] = info
    # 恒等映射检验
    link = r["watched"].get("conv_norm_link")
    if link:
        cols = link["cols"]
        if "sid" in cols and "norm_rec_id" in cols:
            n = link["rows"]
            eq = cur.execute(
                "select count(*) from conv_norm_link where sid = norm_rec_id").fetchone()[0]
            uniq_sid = cur.execute(
                "select count(distinct sid) from conv_norm_link").fetchone()[0]
            uniq_rec = cur.execute(
                "select count(distinct norm_rec_id) from conv_norm_link").fetchone()[0]
            sample = [dict(zip(cols, row)) for row in cur.execute(
                "select * from conv_norm_link order by rowid limit 8")]
            r["identity_test"] = {
                "rows": n, "uniq_sid": uniq_sid, "uniq_norm_rec_id": uniq_rec,
                "sid_eq_norm_rec_id": eq,
                "pct_identity": round(100.0 * eq / n, 2) if n else 0.0,
                "sample": sample,
            }
    # 覆盖率表状态
    for t in ("conversion_coverage", "conv_coverage", "coverage_stat",
              "coverage_stat_deprecated"):
        info = r["watched"].get(t)
        if not info:
            continue
        cols = info["cols"]
        if "valid" in cols:
            vals = dict(cur.execute(
                "select valid, count(*) from %s group by valid" % t).fetchall())
            info["valid_dist"] = vals
        if "with_conv" in cols and "norm_total" in cols:
            info["sum_with_conv"] = cur.execute(
                "select sum(with_conv) from %s" % t).fetchone()[0]
            info["sum_norm_total"] = cur.execute(
                "select sum(norm_total) from %s" % t).fetchone()[0]
    qc = r["watched"].get("quota_conversion")
    if qc and "link_status" in qc["cols"]:
        qc["link_status_dist"] = dict(cur.execute(
            "select link_status, count(*) from quota_conversion group by link_status").fetchall())
    if qc and "sid_semantics" in qc["cols"]:
        qc["sid_semantics_dist"] = dict(cur.execute(
            "select sid_semantics, count(*) from quota_conversion group by sid_semantics").fetchall())
    con.close()
    return r


for tag, path in DBS.items():
    report[tag] = probe(tag, path)

out_dir = os.path.join(ROOT, "out", "engine")
os.makedirs(out_dir, exist_ok=True)
fp = os.path.join(out_dir, "conv_link_audit.json")
with open(fp, "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)
print("WROTE", fp)

for tag in DBS:
    r = report[tag]
    print("==", tag, "exists=%s tables=%s" % (r.get("exists"), r.get("table_count")))
    it = r.get("identity_test")
    if it:
        print("   identity_test rows=%d uniq_sid=%d uniq_rec=%d eq=%d pct=%.2f%%" % (
            it["rows"], it["uniq_sid"], it["uniq_norm_rec_id"],
            it["sid_eq_norm_rec_id"], it["pct_identity"]))
        for s in it["sample"][:6]:
            print("   sample", {k: s[k] for k in s if k in
                               ("idx_id", "sid", "norm_rec_id", "norm_code", "link_status")})
    for t, info in (r.get("watched") or {}).items():
        extra = {k: v for k, v in info.items() if k in
                 ("rows", "valid_dist", "sum_with_conv", "sum_norm_total",
                  "link_status_dist", "sid_semantics_dist")}
        print("   ", t, extra)
