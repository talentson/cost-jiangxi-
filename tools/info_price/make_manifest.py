# -*- coding: utf-8 -*-
"""生成某期的三元组证据 MANIFEST.sha256（Chief 2026-11-11 要求）：
  - CSV（分层后全量）sha256 + 行数
  - unverified 清单 sha256 + 行数
  - 库内 select count(*) / select unit_status,count(*) 导出 + sha256
用法：python make_manifest.py 2021-06 [--csv ...] [--unv ...]
输出：out\\信息价\\_gate\\<期>\\MANIFEST.sha256 与 db_counts.txt
"""
import argparse, hashlib, os, sqlite3, sys, time
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
CSV = os.path.join(WS, "out", "信息价", "csv_2021")
GATE = os.path.join(WS, "out", "信息价", "_gate")


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def rows(p):
    with open(p, "rb") as fh:
        n = sum(1 for _ in fh)
    return n - 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("issue")
    ap.add_argument("--csv", default="")
    ap.add_argument("--unv", default="")
    a = ap.parse_args()
    gdir = os.path.join(GATE, a.issue)
    os.makedirs(gdir, exist_ok=True)
    csvp = a.csv or os.path.join(CSV, a.issue + ".v10.csv")
    unvp = a.unv or os.path.join(CSV, a.issue + ".v10.unverified.csv")
    lines = ["# MANIFEST %s  generated %s" % (a.issue, time.strftime("%Y-%m-%d %H:%M:%S"))]
    for p in (csvp, unvp):
        if os.path.exists(p):
            lines.append("CSV  %s  rows=%d  %s" % (sha(p), rows(p), os.path.basename(p)))
            lines.append("     file=%s" % p)
        else:
            lines.append("MISSING %s" % p)
    # gate.json（含 ⑤ 城市归属结果）一并入 MANIFEST
    gj = os.path.join(WS, "out", "信息价", "_gate", a.issue, "gate.json")
    if os.path.exists(gj):
        import json as _json
        try:
            g = _json.load(open(gj, encoding="utf-8"))
            lines.append("GATE %s  g1=%s g2=%s g4=%s g5=%s city_mismatch=%d leak=%s  %s"
                         % (sha(gj), g.get("g1"), g.get("g2"), g.get("g4"), g.get("g5"),
                            len(g.get("city_mismatch") or []), g.get("leak"), "gate.json"))
        except Exception:
            lines.append("GATE %s  gate.json" % sha(gj))
    else:
        lines.append("MISSING gate.json（⑤ 未跑）")
    # 库内计数导出（可复算）
    con = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
    dbp = os.path.join(gdir, "db_counts.txt")
    with open(dbp, "w", encoding="utf-8") as fh:
        fh.write("issue=%s\n" % a.issue)
        tot = con.execute("select count(*) from info_price where issue=?", (a.issue,)).fetchone()[0]
        fh.write("select count(*) = %d\n" % tot)
        for st, n in con.execute("select unit_status, count(*) from info_price where issue=? group by 1", (a.issue,)):
            fh.write("unit_status %s = %d\n" % (st, n))
        for sc, n in con.execute("select price_scope, count(*) from info_price where issue=? group by 1", (a.issue,)):
            fh.write("price_scope %s = %d\n" % (sc, n))
        row = con.execute("select rows, rows_verified, rows_unverified, source, leak_pages from info_issue where issue=?",
                          (a.issue,)).fetchone()
        fh.write("info_issue = %s\n" % (row,))
    con.close()
    lines.append("DBCOUNTS %s  %s" % (sha(dbp), os.path.basename(dbp)))
    mp = os.path.join(gdir, "MANIFEST.sha256")
    with open(mp, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print("->", mp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
