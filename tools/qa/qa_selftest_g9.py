# -*- coding: utf-8 -*-
"""G9 门禁三态自测：在临时库副本上分别构造 2 / 1 / 0 三种状态，证明退出码与含义一致。

不改动 out\\gld_derived.sqlite（只读源 → 复制到 _tmp 再改）。
"""
import os
import re
import shutil
import sqlite3
import subprocess
import sys

WS = r"D:\dsh\计价软件"
SRC = os.path.join(WS, "out", "gld_derived.sqlite")
GATE = os.path.join(WS, "tools", "qa", "qa_material_price.py")
TMP = os.path.join(WS, "_tmp", "g9_selftest")
PY = sys.executable


def run(db, *args):
    cmd = [PY, GATE, "--db", db] + list(args)
    r = subprocess.run(cmd, capture_output=True)
    out = (r.stdout or b"").decode("utf-8", "replace")
    res = ""
    for ln in out.splitlines():
        if ln.startswith("G9_RESULT="):
            res = ln
    return r.returncode, res, out


def prep(name):
    p = os.path.join(TMP, name)
    if os.path.exists(p):
        os.remove(p)
    shutil.copyfile(SRC, p)
    return p


def main():
    os.makedirs(TMP, exist_ok=True)
    results = []

    # 状态 2a：表不存在
    p = prep("s2a.sqlite")
    c = sqlite3.connect(p)
    c.execute("alter table material_swap_pool rename to pool_bak")
    c.commit()
    c.close()
    rc, res, _ = run(p)
    results.append(("2 表不存在", rc, res, rc == 2))
    os.remove(p)

    # 状态 2b：四列缺一（删 source_level 需要重建表，这里用改名方式模拟列缺失不可行 → 用整表替换）
    p = prep("s2b.sqlite")
    c = sqlite3.connect(p)
    c.execute("""create table t_nolvl as select id,family,member_code,member_name,grade,spec,series,
                 book,material_rowid,price,price_unit,price_source,price_status,rank_in_family,
                 source_ref,tax_included,valid_until from material_swap_pool""")
    c.execute("drop table material_swap_pool")
    c.execute("alter table t_nolvl rename to material_swap_pool")
    c.commit()
    c.close()
    rc, res, _ = run(p)
    results.append(("2 四列缺 source_level", rc, res, rc == 2))
    os.remove(p)

    # 状态 2c：未标注占比超限 —— 必须自己构造（真实库现在已 0% 未标注，不能拿现库当样例）
    p = prep("s2c.sqlite")
    c = sqlite3.connect(p)
    c.execute("update material_swap_pool set source_level=NULL")
    c.commit()
    c.close()
    rc, res, out = run(p)
    mm = re.search(r"有价未标注 ([\d.]+)%", out)
    pct = float(mm.group(1)) if mm else -1
    results.append(("2 未标注 %.0f%%>10%%（构造）" % pct, rc, res, rc == 2 and pct > 10))
    os.remove(p)

    # 状态 1：把一条「审定件里真实用到的材料编码」标成 level=4
    p = prep("s1.sqlite")
    c = sqlite3.connect(p)
    proj = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路", "project.db")
    cc = sqlite3.connect("file:%s?mode=ro" % proj.replace("\\", "/"), uri=True)
    codes = [r[0] for r in cc.execute(
        "select code from resource_version where ver in ('v2','v3')")]
    cc.close()
    hit = None
    for code in codes:
        if c.execute("select count(*) from material_swap_pool where member_code=? and price>0",
                     (code,)).fetchone()[0]:
            hit = code
            break
    if hit is None:
        print("!! 找不到同时存在于审定件与材料池的编码，状态 1 无法构造")
        return 1
    c.execute("update material_swap_pool set source_level=4, source_ref='SELFTEST' where member_code=?",
              (hit,))
    c.commit()
    c.close()
    rc, res, out = run(p, "--max-unmarked", "100")
    results.append(("1 level4 被审定件引用(%s)" % hit, rc, res, rc == 1))
    os.remove(p)

    # 状态 0：全部标成 level=1（低等级）→ 未标注 0%，也无 level≥4
    p = prep("s0.sqlite")
    c = sqlite3.connect(p)
    c.execute("update material_swap_pool set source_level=1, source_ref='SELFTEST:all', "
              "tax_included=0, valid_until='2099-12-31'")
    c.commit()
    c.close()
    rc, res, _ = run(p)
    results.append(("0 全部标注低等级", rc, res, rc == 0))
    os.remove(p)

    # 状态 0'：全标 level=0（不适用分级：人工/机械/定额基价）→ 分母排除 0 → 未标注 0% → PASS
    p = prep("s0b.sqlite")
    c = sqlite3.connect(p)
    c.execute("update material_swap_pool set source_level=0, source_ref='SELFTEST:lvl0'")
    c.commit()
    c.close()
    rc, res, out = run(p)
    ok = rc == 0 and "level=0" in out
    results.append(("0 全标 level=0（不适用分级）", rc, res, ok))
    os.remove(p)

    # 状态 2d：level=0 与未标注混在一起 → 分母只算非 0；再让「非 0 的部分」一半标 level=1、一半留空 = 50%
    p = prep("s2d.sqlite")
    c = sqlite3.connect(p)
    rows = [r[0] for r in c.execute("select id from material_swap_pool where price>0")]
    third = len(rows) // 3
    c.execute("update material_swap_pool set source_level=NULL, source_ref=NULL")
    c.executemany("update material_swap_pool set source_level=0 where id=?", [(i,) for i in rows[:third]])
    rest = rows[third:]
    half = len(rest) // 2
    c.executemany("update material_swap_pool set source_level=1 where id=?", [(i,) for i in rest[:half]])
    c.commit()
    c.close()
    rc, res, out = run(p)
    mm = re.search(r"有价未标注 ([\d.]+)%", out)
    pct = float(mm.group(1)) if mm else -1
    results.append(("2 level0 混杂→未标注 %.0f%%" % pct, rc, res, rc == 2 and 45 <= pct <= 55))
    os.remove(p)

    print("\n===== G9 三态自测 =====")
    ok = True
    for name, rc, res, good in results:
        print("[%s] %-34s rc=%s  %s" % ("PASS" if good else "FAIL", name, rc, res))
        ok = ok and good
    print("\nG9_SELFTEST=%s (%d/%d)" % ("PASS" if ok else "FAIL",
                                       sum(1 for x in results if x[3]), len(results)))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
