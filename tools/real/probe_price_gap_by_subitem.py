# -*- coding: utf-8 -*-
r"""价差链路第一步：同一子目，库内定额三费 vs 源件表-09 单价，逐条比，找基数差来源。
表-09 结构（实测）：R005/R006 列头；子目行 c0=编码 c1=名称 c2=定额单位 c3=数量
  单价 c5=人工 c6=材料 c7=机械 c8=管理费和利润
  合价 c9=人工 c11=材料 c12=机械 c13=管理费和利润
只读。
"""
import datetime
import re
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

WS = Path(r"D:\dsh\计价软件")
sys.path.insert(0, str(WS))
from tools.import_.gbq_xls import read_workbook, to_rows  # noqa: E402

XLS = WS / "samples" / "nas_工程样本" / "建筑工程.xls"
DB = WS / "out" / "sjms_quota.sqlite"
NO_RE = re.compile(r"^[A-Za-z]+\d*-\d+$")


def num(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def main() -> int:
    print(f"RUN_AT={datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    wb = read_workbook(str(XLS))
    s = next(x for x in wb["sheets"]
             if str(x["name"]).strip() == "表-09 工程量清单综合单价分析表")
    rows, nr, nc = to_rows(s["cells"])

    subs = []
    for r in range(nr):
        no = str(rows[r][0]).strip()
        if not NO_RE.match(no):
            continue
        subs.append({
            "row": r, "no": no, "name": str(rows[r][1]).strip(),
            "unit": str(rows[r][2]).strip(), "qty": num(rows[r][3]),
            "p_lab": num(rows[r][5]), "p_mat": num(rows[r][6]), "p_mac": num(rows[r][7]),
            "a_lab": num(rows[r][9]), "a_mat": num(rows[r][11]), "a_mac": num(rows[r][12]),
        })
    print(f"子目行 {len(subs)} 条（源件表-09）")
    print(f"编号去重 {len({x['no'] for x in subs})} 种")

    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    cur = con.cursor()

    print("\n=== 逐条：库内定额费 vs 表-09 单价（同为「每定额单位」口径）===")
    print(f"{'编号':<10}{'定额单位':<10}{'库内人工':>12}{'件人工':>10}"
          f"{'库内材料':>12}{'件材料':>10}{'库内机械':>12}{'件机械':>10}")
    diff_lab = diff_mat = diff_mac = 0.0
    miss = []
    agg = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0, 0.0, 0.0])
    for x in subs:
        rr = cur.execute(
            'SELECT 人工费, 材料费, 机械费 FROM quota WHERE 编号=? LIMIT 1',
            (x["no"],)).fetchone()
        if not rr:
            miss.append(x["no"])
            continue
        kl, km, kx = (num(rr[0]) or 0.0, num(rr[1]) or 0.0, num(rr[2]) or 0.0)
        pl, pm, px = (x["p_lab"] or 0.0, x["p_mat"] or 0.0, x["p_mac"] or 0.0)
        if any(abs(v) > 0.005 for v in (kl, km, kx, pl, pm, px)):
            print(f"{x['no']:<10}{x['unit']:<10}{kl:>12,.2f}{pl:>10,.2f}"
                  f"{km:>12,.2f}{pm:>10,.2f}{kx:>12,.2f}{px:>10,.2f}")
        a = agg[x["no"]]
        a[0] += kl; a[1] += pl; a[2] += km; a[3] += pm; a[4] += kx; a[5] += px

    print(f"\n库内无此编号：{len(miss)} 条 {sorted(set(miss))[:12]}")
    print("\n=== 按编号汇总（每定额单位金额之和，未乘数量）===")
    tl = tm = tx = pl2 = pm2 = px2 = 0.0
    for no in sorted(agg):
        kl, pl, km, pm, kx, px = agg[no]
        tl += kl; pl2 += pl; tm += km; pm2 += pm; tx += kx; px2 += px
    print(f"  人工 库内 {tl:,.2f} ｜ 件 {pl2:,.2f} ｜ 差 {pl2-tl:+,.2f}")
    print(f"  材料 库内 {tm:,.2f} ｜ 件 {pm2:,.2f} ｜ 差 {pm2-tm:+,.2f}")
    print(f"  机械 库内 {tx:,.2f} ｜ 件 {px2:,.2f} ｜ 差 {px2-tx:+,.2f}")
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
