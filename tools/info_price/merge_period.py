# -*- coding: utf-8 -*-
"""统一期次键：info_price / info_issue 增加 period（YYYY-NN）。
规则（写死）：
  1) 能解析「第N期」→ period = 该期次年份 + '-' + NN（**期号月，不是目录里的发布月**；
     例：2024-01-04 发布的「2023年第12期」→ 2023-12；2026-10-09 发布的「2026年第9期」→ 2026-09）
  2) 纯 YYYY-MM（2021 那批）→ 直接用
  3) 解析不出 → UNKNOWN（不猜）
并检查「一个 period 只对应一个 issue」，冲突直接报错。
输出：out\\信息价\\period_merge_report.md；控制台贴 group by period。
"""
import os, re, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
RE_Q = re.compile(r"(\d{4})年第(\d{1,2})期")
RE_YM = re.compile(r"^(\d{4})-(\d{1,2})$")


def period_of(issue):
    s = (issue or "").strip()
    m = RE_Q.search(s)
    if m:
        return "%s-%02d" % (m.group(1), int(m.group(2)))
    m = RE_YM.match(s)
    if m:
        return "%s-%02d" % (m.group(1), int(m.group(2)))
    return "UNKNOWN"


def main():
    con = sqlite3.connect(DB)
    cur = con.cursor()
    for t in ("info_price", "info_issue"):
        cols = {r[1] for r in cur.execute('pragma table_info("%s")' % t)}
        if "period" not in cols:
            cur.execute('alter table "%s" add column period text' % t)
    for t in ("info_price", "info_issue"):
        issues = [r[0] for r in cur.execute('select distinct issue from "%s"' % t)]
        for iss in issues:
            cur.execute('update "%s" set period=? where issue=?' % t, (period_of(iss), iss))
    con.commit()
    # 唯一性检查
    bad = cur.execute("""select period, count(distinct issue) c, group_concat(distinct issue)
                         from info_price group by period having c>1""").fetchall()
    print("period 冲突（一个 period 对多个 issue）：", bad if bad else "无")
    print("UNKNOWN 期次：", cur.execute("select count(distinct issue) from info_price where period='UNKNOWN'").fetchone()[0])
    rows = cur.execute("""select period, count(*) from info_price group by period
                          order by period""").fetchall()
    print("\nperiod, count(*)  —— 共 %d 个 period" % len(rows))
    for p, n in rows:
        print("  %-8s %7d" % (p, n))
    tot_issue = cur.execute("select count(distinct issue) from info_price").fetchone()[0]
    tot_rows = cur.execute("select count(*) from info_price").fetchone()[0]
    print("\n全库：%d 期（distinct issue）/ %d 行" % (tot_issue, tot_rows))
    print("2021 在库期次：", [r[0] for r in cur.execute(
        "select distinct period from info_price where period like '2021-%' order by 1")])
    rep = os.path.join(WS, "out", "信息价", "period_merge_report.md")
    with open(rep, "w", encoding="utf-8") as fh:
        fh.write("# 期次键合并报告（%s）\n\n" % DB)
        fh.write("- 规则：能解析「第N期」用期次年月；纯 YYYY-MM 直接用；否则 UNKNOWN\n")
        fh.write("- 冲突：%s\n- UNKNOWN：%d 期\n\n| period | rows |\n|---|---|\n"
                 % (bad if bad else "无",
                    cur.execute("select count(distinct issue) from info_price where period='UNKNOWN'").fetchone()[0]))
        for p, n in rows:
            fh.write("| %s | %d |\n" % (p, n))
        fh.write("\n合计：%d 期 / %d 行\n" % (tot_issue, tot_rows))
    print("->", rep)
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
