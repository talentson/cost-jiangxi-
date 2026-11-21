# -*- coding: utf-8 -*-
"""材料价「一码多价」歧义门禁（只读）。

规矩（Chief 2026-11-19 立即生效）：
  取价函数遇「同一材料编码对应多组 (名称, 价格)」→ 必须返回歧义（列出全部候选），
  **不进合计、不静默取第一行**；落表-04 写「价格歧义·不出数」并列出候选。
  理由：静默取第一条 = 每次重跑可能换一个价，而金额照出、没人报错
        —— 与「跨库借价」同一形态。

判据：`material_price` 里存在多少「同编码多(名称,价格)」组。
      存在即 FAIL（exit 1），逐组列出候选，供取价侧转为歧义。
      全无歧义才 PASS（exit 0）。

用法：python tools\\import_\\check_material_price_ambiguity.py [--db PATH]
"""
import os
import sqlite3
import sys
from pathlib import Path

WS = Path(__file__).resolve().parents[2]
DB = WS / "out" / "sjms_quota.sqlite"


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="材料价一码多价歧义门禁")
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--limit", type=int, default=40, help="最多列出多少组")
    args = ap.parse_args(argv)
    db = Path(args.db)
    if not db.is_file():
        print("FAIL 缺库：%s" % db)
        return 1

    con = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)
    try:
        tot = con.execute("select count(*) from material_price").fetchone()[0]
        uni = con.execute("select count(distinct 材料编码) from material_price").fetchone()[0]
        groups = con.execute("""
            select 材料编码, count(distinct 名称||'|'||价格) k, count(*) n
            from material_price
            where 材料编码 is not null and 材料编码 <> ''
            group by 材料编码 having k > 1
            order by k desc, n desc
        """).fetchall()
        print("行=%d ｜ 去重编码=%d ｜ 一码多价组=%d" % (tot, uni, len(groups)))
        kinds = {}
        for code, k, n in groups[: args.limit]:
            cand = con.execute(
                "select 名称, 价格 from material_price where 材料编码=? "
                "group by 名称, 价格", (code,)).fetchall()
            names = {c[0] for c in cand}
            prices = {(c[1] or "").strip() for c in cand}
            nonempty = {p for p in prices if p}
            if len(names) > 1:
                kind = "编码复用（同码多名）"
            elif len(nonempty) > 1:
                kind = "跨库价差（同名同码不同价）"
            elif "" in prices and nonempty:
                kind = "空价 + 有价混存"
            else:
                kind = "其它"
            kinds[kind] = kinds.get(kind, 0) + 1
            print()
            print("  编码 %s ｜ 组合=%d ｜ 行=%d ｜ **%s**" % (code, k, n, kind))
            for name, price, lib, c in con.execute(
                    "select 名称, 价格, 库, count(*) from material_price "
                    "where 材料编码=? group by 名称, 价格, 库 order by 库, 名称", (code,)):
                print("      %-8s %-44s 价格=%-10s ×%d"
                      % (lib, (name or "")[:42], (price if price not in (None, "") else "(空)"), c))
        if len(groups) > args.limit:
            print("\n  …其余 %d 组未列（--limit 调大）" % (len(groups) - args.limit))
        print()
        print("按性质：%s" % kinds)
        if len(groups) > args.limit:
            print("\n  …其余 %d 组未列（--limit 调大）" % (len(groups) - args.limit))
    finally:
        con.close()

    ok = not groups
    print()
    print("MATERIAL_PRICE_AMBIGUITY=%s 歧义组=%d" % ("PASS" if ok else "FAIL", len(groups)))
    if not ok:
        print("→ 取价侧必须把上述编码当歧义返回（列候选、不进合计），不得静默取第一行")
    return 0 if ok else 1


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    sys.exit(main())
