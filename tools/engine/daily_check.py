# -*- coding: utf-8 -*-
"""数据巡检：比对生产层/有价/可计价/缺口与基线，掉幅超阈值即告警。

用法：
    python tools/engine/daily_check.py            # 巡检并与基线比较
    python tools/engine/daily_check.py --set-base # 把当前值写成新基线
输出：一行结论 + 退出码（0 正常 / 3 有告警）
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys

sys.path.insert(0, r"D:/dsh/计价软件")
sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")

DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
BASE = r"D:/dsh/计价软件/docs/reference/巡检基线.json"
DROP = 0.05          # 允许掉幅 5%


def metrics() -> dict:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    q = lambda s: con.execute(s).fetchone()[0]
    out = {
        "production": q("SELECT COUNT(*) FROM quota_book"),
        "priced": q("SELECT COUNT(*) FROM quota_book WHERE ifnull(基价,0)>0"),
        "candidates": q("SELECT COUNT(*) FROM quota_book_cand"),
        "quarantined": q("SELECT COUNT(*) FROM quota_book_quarantine"),
        "consum_full": q("SELECT COUNT(*) FROM quota_consum_check WHERE 状态='完整'"),
        "priceable": q("SELECT COUNT(*) FROM quota_price_calc WHERE 可计价=1"),
    }
    con.close()
    out["price_ratio"] = round(out["priced"] / max(out["production"], 1), 3)
    return out


def main() -> int:
    cur = metrics()
    if "--set-base" in sys.argv:
        os.makedirs(os.path.dirname(BASE), exist_ok=True)
        json.dump(cur, open(BASE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print("基线已写入：", {k: cur[k] for k in ("production", "priced", "price_ratio")})
        return 0
    if not os.path.isfile(BASE):
        print("无基线，请先 --set-base")
        return 0
    base = json.load(open(BASE, encoding="utf-8"))
    alarms = []
    for k in ("production", "priced", "consum_full", "priceable"):
        b, c = base.get(k, 0), cur.get(k, 0)
        if b and c < b * (1 - DROP):
            alarms.append("%s %d→%d（-%.0f%%）" % (k, b, c, 100.0 * (b - c) / b))
    if cur["price_ratio"] < base.get("price_ratio", 0) - 0.03:
        alarms.append("有价率 %.1f%%→%.1f%%" % (100 * base["price_ratio"], 100 * cur["price_ratio"]))
    print("巡检：生产 %d｜有价 %d（%.1f%%）｜消耗量完整 %d｜可计价 %d"
          % (cur["production"], cur["priced"], 100 * cur["price_ratio"],
             cur["consum_full"], cur["priceable"]))
    if alarms:
        print("告警：" + "；".join(alarms))
        return 3
    print("正常")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
