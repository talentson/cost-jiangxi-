# -*- coding: utf-8 -*-
"""用 source_id 反查信息价原名，判 13 路表-05 命中行是否被「短名」污染。

不必等任何人另出「逐行匹配结果」：表-05 每行已有 source_id，能直接连库取原 name。
判据与 check_material_match_quality.py 的 MQ1 一致：
  info_name 去空白后长度 <= 2，且是材料名的真子串、且不等于材料名 → 短名命中。
"""
import glob
import json
import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")


def main():
    c = sqlite3.connect(DB)
    tabs = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    print("库表:", tabs)
    # 找带 id 与 name 的表
    tgt = None
    for t in tabs:
        cols = [r[1] for r in c.execute("PRAGMA table_info(%s)" % t)]
        if "id" in cols and "name" in cols:
            tgt = (t, cols)
            break
    if not tgt:
        print("没找到 id+name 表")
        return 2
    t, cols = tgt
    print("用表 %s，列 %s" % (t, cols))

    ids = []
    books = {}
    for fp in sorted(glob.glob(os.path.join(WS, "out", "projects", "real", "*", "out",
                                            "表-05_主要材料及价差_*.json"))):
        if "验证" in fp or "LIMITED" in fp:
            continue
        d = json.load(open(fp, encoding="utf-8"))
        for r in d.get("行", []) or []:
            if r.get("source_id"):
                # source_id 在 13 本里类型混用（115 个 int + 27 个 str），
                # 不统一成 int 就会拿 str 值去查 int 键，27 条落空——
                # 那是本工具的类型 bug，不是"库里被删了行"（2026-11-13 被计价测试纠正）。
                sid = int(r["source_id"])
                ids.append(sid)
                books[sid] = (d.get("工程"), r)
    if not ids:
        print("没有任何 source_id，无法反查")
        return 2

    q = "SELECT id, name, unit FROM %s WHERE id IN (%s)" % (t, ",".join("?" * len(ids)))
    name_of = {}
    for rid, nm, un in c.execute(q, ids):
        name_of[rid] = (nm, un)

    print("\n== 有 source_id 的命中行 %d 条，按 MQ1 判短名 ==" % len(ids))
    short = []
    missing = 0
    scope_bad = []
    for rid in ids:
        eng, row = books[rid]
        if rid not in name_of:
            missing += 1
            continue
        nm, un = name_of[rid]
        inf = (nm or "").strip()
        mat = (row.get("name") or "").strip()
        flag = len(inf) <= 2 and inf != mat and inf in mat
        if flag:
            short.append((eng, mat, inf, row.get("info_price"), un))
        # 省价被按市区口径排除的行：行仍在库、city='全省'、level=1。
        # 这类若不被显式排除，会以「全省价当本市值」进 city_hit，方向与短名污染相反。
        if str(row.get("status") or "").startswith("归属不符"):
            scope_bad.append((eng, mat, rid, un))
    print("  库里查不到该 id：%d 条" % missing)
    print("  **短名命中：%d 条**" % len(short))
    for x in short[:20]:
        print("   %-14s %-16s ← info「%s」价=%s 单位=%s" % (x[0][-8:], x[1][:16], x[2], x[3], x[4]))
    print("  归属不符·非本地口径（省价被排除）：%d 条 —— 算 city_hit 前必须排除" % len(scope_bad))
    for x in scope_bad[:5]:
        print("   %-12s %-14s id=%s" % (x[0][-8:], x[1][:14], x[2]))
    ok = (not short) and missing == 0
    print("\nRESULT=%s 短名=%d / 反查成功=%d / 查不到=%d"
          % ("PASS" if ok else "FAIL", len(short), len(ids) - missing, missing))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
