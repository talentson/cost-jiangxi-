# -*- coding: utf-8 -*-
"""按闸门结果调整入库：某期不通过则从库中剔除（info_price/info_issue 都不留）。
用法：python drop_issue.py 2021-01 --why "缺规格抽检通过率 80% <90%"
"""
import argparse, os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("issue")
    ap.add_argument("--why", default="")
    a = ap.parse_args()
    con = sqlite3.connect(DB)
    cur = con.cursor()
    n0 = cur.execute("select count(*) from info_price where issue=?", (a.issue,)).fetchone()[0]
    cur.execute("delete from info_price where issue=?", (a.issue,))
    cur.execute("delete from info_issue where issue=?", (a.issue,))
    con.commit()
    n1 = cur.execute("select count(*) from info_price").fetchone()[0]
    ni = cur.execute("select count(*) from info_issue").fetchone()[0]
    print("剔除 %s：删除 %d 行（原因：%s）；全库剩 %d 期 / %d 行" % (a.issue, n0, a.why, ni, n1))
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
