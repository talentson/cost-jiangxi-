# -*- coding: utf-8 -*-
"""版本口径判据（只读）：库里 project_summary 的规费/税金必须能对到**某一个** version_info 版本，
并对得上那版的 total；三版各自须满足 A+M+GF+TAX × 0.945 = total。

为什么要有它（2026-11-16，合盛路暴露）：
  version_info 的 v1/v2 来自「审核书」目录的 合盛路.xlsx，v3 来自「结算审核」目录的同名文件
  —— 同名不同源。project_summary 存的是 v3。任何拿 project_summary 去比 v1/v2 的结论都是跨口径。
  文字说明会被抄回代码，只有断言不会，所以这里把「对得上哪一版」算出来。

判定（每库一档）：
  MATCH_v3 / MATCH_v1 / MATCH_v2   汇总行与某版 gf+tax 同时相等（精确到 0.01）
  MIXED                            规费对得上 A 版、税金对得上 B 版 → 混版本（缺陷）
  NO_MATCH                         两处都对不上任何一版（数据问题，不猜）
  NO_VERSION / NO_SUMMARY          缺表（如实记，不判）
另外每库校验三版恒等式 A+M+GF+TAX ×0.945 == total；不成立记 BROKEN_IDENTITY。

用法：python tools\\real\\check_version_caliber.py
退出码：0 全部 MATCH 且恒等式成立 / 1 有 MIXED、NO_MATCH 或 BROKEN_IDENTITY
"""
import glob
import os
import sqlite3
import sys
from decimal import Decimal as D

WS = r"D:\dsh\计价软件"
REAL = os.path.join(WS, "out", "projects", "real")
K = D("0.945")
Q = D("0.01")


def _d(x):
    if x is None:
        return None
    s = str(x).strip().replace(",", "")
    return None if s in ("", "None", "null") else D(s)


def _tables(con):
    return {r[0] for r in con.execute("select name from sqlite_master where type='table'")}


def check_db(db):
    con = sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)
    con.row_factory = sqlite3.Row
    out = {"db": os.path.relpath(db, WS), "verdict": "", "detail": ""}
    tabs = _tables(con)
    if "version_info" not in tabs or "project_summary" not in tabs:
        out["verdict"] = "NO_VERSION" if "version_info" not in tabs else "NO_SUMMARY"
        con.close()
        return out

    vers = {}
    broken = []
    for r in con.execute("select * from version_info"):
        v = r["ver"]
        vers[v] = {"label": r["label"], "a": _d(r["a"]), "m": _d(r["m"]),
                   "gf": _d(r["gf"]), "tax": _d(r["tax"]), "total": _d(r["total"])}
        vv = vers[v]
        if None not in (vv["a"], vv["m"], vv["gf"], vv["tax"], vv["total"]):
            s = vv["a"] + vv["m"] + vv["gf"] + vv["tax"]
            if (s * K).quantize(Q) != vv["total"]:
                broken.append("%s: (A+M+GF+TAX)×0.945=%s ≠ total %s"
                              % (v, (s * K).quantize(Q), vv["total"]))

    ps_gf = ps_tax = None
    for r in con.execute("select label,amount from project_summary"):
        lab = str(r["label"] or "")
        if lab == "规费":
            ps_gf = _d(r["amount"])
        elif lab.startswith("税金"):
            ps_tax = _d(r["amount"])
    con.close()

    if ps_gf is None or ps_tax is None:
        out["verdict"] = "NO_SUMMARY"
        out["detail"] = "project_summary 缺 规费/税金 行（ps_gf=%s ps_tax=%s）" % (ps_gf, ps_tax)
        return out

    hit_gf = [v for v, x in vers.items() if x["gf"] is not None and x["gf"] == ps_gf]
    hit_tax = [v for v, x in vers.items() if x["tax"] is not None and x["tax"] == ps_tax]
    both = [v for v in hit_gf if v in hit_tax]
    if both:
        out["verdict"] = "MATCH_%s" % both[0]
        out["detail"] = "%s %s" % (both[0], vers[both[0]]["label"])
    elif hit_gf and hit_tax:
        out["verdict"] = "MIXED"
        out["detail"] = "规费对得上 %s、税金对得上 %s（混版本）" % (hit_gf, hit_tax)
    else:
        out["verdict"] = "NO_MATCH"
        out["detail"] = ("汇总 规费=%s 税金=%s；各版 规费/税金=%s"
                         % (ps_gf, ps_tax,
                            {v: (x["gf"], x["tax"]) for v, x in vers.items()}))
    if broken:
        out["verdict"] += "+BROKEN_IDENTITY"
        out["detail"] += " ｜ 恒等式不成立：" + "；".join(broken)
    return out


def main():
    dbs = sorted(glob.glob(os.path.join(REAL, "*", "project.db")))
    print("=" * 100)
    print("版本口径判据：%d 个真实工程库（%s）" % (len(dbs), REAL))
    rows = [check_db(d) for d in dbs]
    bad = []
    for r in rows:
        tag = r["verdict"].split("+")[0]
        ok = tag.startswith("MATCH_") or tag in ("NO_VERSION", "NO_SUMMARY")
        if not ok or "BROKEN_IDENTITY" in r["verdict"]:
            bad.append(r)
        print("  %-28s %-18s %s" % (os.path.basename(os.path.dirname(r["db"])),
                                    r["verdict"], r["detail"][:70]))
    print("-" * 100)
    from collections import Counter
    print("分布：%s" % dict(Counter(r["verdict"].split("+")[0] for r in rows)))
    print("VERSION_CALIBER=%s 异常=%d" % ("PASS" if not bad else "FAIL", len(bad)))
    for r in bad:
        print("  !! %s ｜ %s ｜ %s" % (r["db"], r["verdict"], r["detail"][:160]))
    print("=" * 100)
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
