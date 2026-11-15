# -*- coding: utf-8 -*-
"""G9 材料价门禁自测：三态（通过／不通过／未实施）都要有反证样例。

用法：python tools\\real\\selftest_material_price_gate.py
退出码：0=全部通过；1=有断言失败。
"""
import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import material_price_gate as g  # noqa: E402

FAILS = []


def chk(name, got, want):
    ok = got == want
    print("  %-4s %-50s got=%s want=%s" % ("PASS" if ok else "FAIL", name, got, want))
    if not ok:
        FAILS.append(name)


def make_pool(path, with_cols, rows):
    if os.path.exists(path):
        os.remove(path)          # 每个情形重建，避免 table already exists
    con = sqlite3.connect(path)
    cols = ("id integer, family text, member_code text, member_name text, "
            "price real, price_source text, price_status text")
    if with_cols:
        cols += ", source_level integer, source_ref text, tax_included integer, valid_until text"
    con.execute("create table material_swap_pool (%s)" % cols)
    for r in rows:
        if with_cols:
            code, price, lvl = r
            # level=0 代表「不适用分级」，真实数据里它必须有证据：定额库来源或人工/机械名称。
            # 样例也照实构造，否则会被「level=0 必须有据」这条判据正确拦下。
            nm = "综合工日" if lvl == 0 else ""
            psrc = "消耗量.csv:az2005/Cazde02.des" if lvl == 0 else ""
            con.execute("insert into material_swap_pool(member_code,member_name,price,price_source,source_level)"
                        " values (?,?,?,?,?)", (code, nm, price, psrc, lvl))
        else:
            con.execute("insert into material_swap_pool(member_code,price) values (?,?)", (r[0], r[1]))
    con.commit()
    con.close()


def make_project(dirpath, codes):
    os.makedirs(dirpath, exist_ok=True)
    dbp = os.path.join(dirpath, "project.db")
    if os.path.exists(dbp):
        os.remove(dbp)
    con = sqlite3.connect(dbp)
    con.execute("create table resource_version (id integer, ver integer, code text)")
    for i, c in enumerate(codes, 1):
        con.execute("insert into resource_version(id,ver,code) values (?,1,?)", (i, c))
    con.commit()
    con.close()


def main():
    tmp = tempfile.mkdtemp(prefix="g9_")
    pool = os.path.join(tmp, "pool.db")
    proj_root = os.path.join(tmp, "projects")

    print("=== 情形 A：缺四列 → 必须判「未实施」exit 2 ===")
    make_pool(pool, False, [("M1", 10.0, 1)])
    rc = g.main(["--pool", pool, "--projects", proj_root])
    chk("exit", rc, 2)

    print("\n=== 情形 B：四列齐、高等级未被引用 → PASS exit 0 ===")
    make_pool(pool, True, [("M1", 10.0, 1), ("M2", 20.0, 3), ("M9", 30.0, 5)])
    make_project(os.path.join(proj_root, "P1"), ["M1", "M2"])
    rc = g.main(["--pool", pool, "--projects", proj_root])
    chk("exit", rc, 0)

    print("\n=== 情形 C：高等级(M9 level5)进了审定件 → FAIL exit 1 ===")
    make_project(os.path.join(proj_root, "P2"), ["M1", "M9"])
    rc = g.main(["--pool", pool, "--projects", proj_root])
    chk("exit", rc, 1)

    print("\n=== 情形 D：level=4 恰好是边界，被引用 → 仍应 FAIL（>=4 禁入）===")
    make_pool(pool, True, [("M1", 10.0, 1), ("M4", 40.0, 4)])
    make_project(os.path.join(proj_root, "P3"), ["M4"])
    rc = g.main(["--pool", pool, "--projects", proj_root])
    chk("exit", rc, 1)

    print("\n=== 情形 E：level=3（省级信息价）被引用 → 应 PASS，不能一刀切 ===")
    make_pool(pool, True, [("M3", 30.0, 3)])
    make_project(os.path.join(proj_root, "P4"), ["M3"])
    rc = g.main(["--pool", pool, "--projects", proj_root])
    chk("exit", rc, 0)

    print("\n=== 情形 F：取不到审定件材料编码 → 判 UNVERIFIED exit 2，不许当通过 ===")
    make_pool(pool, True, [("M1", 10.0, 1)])
    rc = g.main(["--pool", pool, "--projects", os.path.join(tmp, "no_such_dir")])
    chk("exit", rc, 2)

    print("\n=== 情形 G：有价但级别未标注占比 > 上限 → 必须 UNVERIFIED exit 2 ===")
    print("    （NULL 不等于「低等级」，把 NULL 当安全就是「查不到报绿」）")
    make_pool(pool, True, [("M1", 10.0, 1), ("M2", 20.0, None)])
    make_project(os.path.join(proj_root, "P5"), ["M1", "M2"])
    rc = g.main(["--pool", pool, "--projects", proj_root])
    chk("exit", rc, 2)

    print("\n=== 情形 H：未标注但都是无价行 → 不算问题，应 PASS ===")
    make_pool(pool, True, [("M1", 10.0, 1), ("M2", None, None)])
    make_project(os.path.join(proj_root, "P6"), ["M1"])
    rc = g.main(["--pool", pool, "--projects", proj_root])
    chk("exit", rc, 0)

    print("\n=== 情形 I：人工/机械标 level=0（不适用分级）→ 不计入分母，应 PASS ===")
    print("    （五级只管材料；但 level=0 的桶必须单独计数，不能静默剔除）")
    make_pool(pool, True, [("M1", 10.0, 1), ("L1", 100.0, 0), ("L2", 200.0, 0), ("L3", 300.0, 0)])
    make_project(os.path.join(proj_root, "P7"), ["M1"])
    rc = g.main(["--pool", pool, "--projects", proj_root])
    chk("exit", rc, 0)

    print("\n=== 情形 J：level=0 与未标注混在一起 → 未标注仍按非零分母算 ===")
    make_pool(pool, True, [("M1", 10.0, 1), ("L1", 100.0, 0), ("M2", 20.0, None)])
    make_project(os.path.join(proj_root, "P8"), ["M1"])
    rc = g.main(["--pool", pool, "--projects", proj_root])
    chk("exit", rc, 2)          # 分母=2、未标注=1 → 50% >> 10%

    print("\nRESULT=%s 失败%d项" % ("PASS" if not FAILS else "FAIL", len(FAILS)))
    for f in FAILS:
        print("  - %s" % f)
    return 0 if not FAILS else 1


if __name__ == "__main__":
    raise SystemExit(main())
