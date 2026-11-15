# -*- coding: utf-8 -*-
"""独立复核 Chief 这轮的两处：① gld.sqlite 有无索引/查询计划；② 2004 借价「可补/名称一致」两列与总数。

只读，不改任何库。
复现：& 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' tools\\engine\\34_verify_borrow_and_index.py
"""
import csv
import io
import sqlite3
import sys
import time
import pathlib

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = pathlib.Path(__file__).resolve().parent.parent.parent
DB = BASE / "out" / "gld.sqlite"
CSV = BASE / "out" / "2017各册校验.csv"


def main():
    print("=" * 90)
    print("① gld.sqlite 索引/查询计划")
    con = sqlite3.connect(str(DB))
    cur = con.cursor()
    idx = list(cur.execute("select type,name,tbl_name from sqlite_master where type in ('index','trigger')"))
    print("  index/trigger 对象数:", len(idx), idx[:6])
    for q in ("select * from norm_item where code=?", "select * from norm_item where name=?"):
        plan = [r[-1] for r in cur.execute("explain query plan " + q, ("x",))]
        print("  EXPLAIN:", q, "->", plan)
    t0 = time.time()
    for i in range(50):
        cur.execute("select count(*) from norm_item where code=?", ("1-1",)).fetchone()
    dt = (time.time() - t0) / 50 * 1000
    print("  50 次按 code 查询: 平均 %.2f ms/次" % dt)
    n = cur.execute("select count(*) from norm_item").fetchone()[0]
    print("  norm_item", n)
    con.close()

    print("=" * 90)
    print("② 2004 借价两列与总数（源 out\\2017各册校验.csv）")
    rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
    total_borrow = total_name = 0
    zero_name = 0
    zero_name_rows = []
    for r in rows:
        try:
            b = int(float(str(r["可补基价"] or 0).replace(",", "")))
            nm = int(float(str(r["名称一致数"] or 0).replace(",", "")))
        except ValueError:
            continue
        total_borrow += b
        total_name += nm
        if b > 0 and nm == 0:
            zero_name += b
            zero_name_rows.append((r["分册"], b))
        if "安装工程消耗量定额及单位估价表(2004)" in r["分册"] or "装饰装修工程消耗量定额及统一基价表(2004)" in r["分册"]:
            print("  %s: 同编号 %s / 可补 %s / 可补价率 %s / 名称一致 %s (%s%%)"
                  % (r["分册"], r["sjms同编号"], r["可补基价"], r["可补价率%"],
                     r["名称一致数"], r["名称一致率%"]))
    print("  合计: 可补基价 %d / 名称一致 %d / 同号异名差 %d" % (total_borrow, total_name,
                                                       total_borrow - total_name))
    print("  名称一致=0 但可补>0 的册:", zero_name_rows, "合计", zero_name, "条")
    print("  ↑ 这 %d 条（Chief 说 902）属「编号撞上但名称完全不同」，查清前不进可借" % zero_name)
    print("  注：本节核的是 CSV「名称一致数」列（前 8 字口径，已废弃）；正式借价口径见 01 §20.5"
          "（编号命中 + 归一化名称全等 + 基价>0，安装 14,132 / 装饰 4,129），"
          "复核用数据侧 tools\\check_sqlite_idx_and_names.py。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
