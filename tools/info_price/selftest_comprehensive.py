# -*- coding: utf-8 -*-
"""(综合) 后缀三类判定回归（Chief 2026-11-14）：
   必绿：铁件(综合) ← 铁件（范围综合价限定，同品目）
   必红：10m基础铁件，法兰安装（组合件，unit=套）
   必红：盲道吸水砖 ← 吸水砖（品种限定，异品目，不得剥离）
   必红：工字钢 ← 铁件（不同品目，LCS 不得放行）
"""
import os, sys, sqlite3
sys.stdout.reconfigure(encoding="utf-8")
HERE = r"D:\dsh\计价软件"
sys.path.insert(0, os.path.join(HERE, "tools", "engine"))
import info_price as M
DB = os.path.join(HERE, r"out\信息价\info_price.sqlite")
con = sqlite3.connect("file:" + DB.replace("\\", "/") + "?mode=ro", uri=True)
def pool_of(names):
    out = []
    for nm in names:
        for iid, n, sp, u, pr in con.execute(
                "select id,name,ifnull(spec,''),ifnull(unit,''),price from info_price "
                "where issue='2021-06' and name=? and ifnull(usable,1)=1 and price>0 "
                "and (city='景德镇' or city='全省')", (nm,)):
            out.append({"id": iid, "name": n, "spec": sp, "unit": u, "price": pr,
                        "_nk": M.norm(n), "_ns": M.norm(sp), "_nu": M.norm(u),
                        "_fam": M.family_of(n)})
    return out
inst = object.__new__(M.InfoPrice)
cases = []
def run(label, qname, qunit, pool_names, want):
    pool = pool_of(pool_names)
    cand, how, note, miss = inst._match_in_pool(pool, qname, "", qunit)
    got = bool(cand)
    ok = (got == want)
    cases.append(ok)
    print("  %s %-34s 查询=%-16r 单位=%-4s -> 命中=%-5s how=%r note=%r miss=%r"
          % ("PASS" if ok else "FAIL", label, qname, qunit, got, how, note, miss))
run("铁件(综合) 必须命中", "铁件(综合)", "kg", ["铁件"], True)
run("10m基础铁件，法兰安装 必须红", "10m基础铁件，法兰安装", "套", ["铁件"], False)
run("盲道吸水砖 必须红(品种限定)", "盲道吸水砖", "m2", ["吸水砖"], False)
run("工字钢 必须红(异品目)", "工字钢", "kg", ["铁件"], False)
# 纯函数断言
c = cases + [M.strip_comprehensive(M.norm("铁件(综合)")) == M.norm("铁件"),
             M.strip_comprehensive(M.norm("盲道吸水砖")) == M.norm("盲道吸水砖"),
             M.strip_comprehensive(M.norm("碎石(综合价)")) == M.norm("碎石")]
print("\nCOMPREHENSIVE_SELFTEST=%s 断言=%d 失败=%d" % ("PASS" if all(c) else "FAIL", len(c), c.count(False)))
sys.exit(0 if all(c) else 1)
