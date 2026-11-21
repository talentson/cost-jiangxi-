# -*- coding: utf-8 -*-
"""勘误材料价的 B 码引用追踪（只读）：谁还在引旧码、有没有子目同时引新旧两个码。

背景（2026-11-19）：勘误表把四种材料的价格改了，但库内表现为「新旧两条记录并存」：
  沥青砂浆     B{2281}=833.73(旧/误)  vs  B{2280}普通沥青砂浆1:2:7=687.93(新/正)
  沥青胶泥     B{2130}=3712.06(旧/误) vs  B{2131}=3659.58(新/正)
  耐酸沥青混凝土 B{2320}=729.52(旧/误) vs 「沥青混凝土中粒式」=602.02(新/正) 【同码两名】
  石油沥青玛蹄脂 旧值 1863 全库 0 命中（已替换）

判据：只要有一个子目（定额编号）的消耗量里还引旧码，则「材料费 = 勘误前价」有实证；
否则写「已全替换」并给 0 条证据。
"""
import sqlite3
from pathlib import Path

WS = Path(r"D:\dsh\计价软件")
DB = WS / "out" / "sjms_quota.sqlite"

PAIRS = [
    ("沥青砂浆", "B{2281}", "B{2280}"),
    ("沥青胶泥", "B{2130}", "B{2131}"),
    ("耐酸沥青混凝土", "B{2320}", "B{2320}"),   # 同码两名，单独处理
]


def main():
    con = sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)
    print("=" * 96)
    print("【1】每个 B 码被多少子目引用（consumption.名称 以该 B 码开头）")
    for label, old, new in PAIRS:
        for tag, code in (("旧", old), ("新", new)):
            if tag == "新" and code == old:
                continue
            rows = con.execute(
                "select count(*), count(distinct 定额编号) from consumption "
                "where 名称 like ?", (code + "%",)).fetchone()
            print("   %-16s %s %-10s 消耗量行=%-4d 涉及定额=%-4d"
                  % (label, tag, code, rows[0], rows[1]))

    print()
    print("=" * 96)
    print("【2】引了旧码的定额编号（关键：这些子目的材料费就是勘误前价）")
    for label, old, new in PAIRS:
        rows = con.execute(
            "select 定额编号, 库, 单位, 单价, 数量, 合价 from consumption "
            "where 名称 like ? order by 定额编号 limit 12", (old + "%",)).fetchall()
        print("   %s 旧码 %s：%d 条" % (label, old, len(rows)))
        for r in rows[:12]:
            print("      %-10s %-8s 单价=%-9s 数量=%-8s 合价=%s"
                  % (r[0], r[1], r[3], r[4], r[5]))

    print()
    print("=" * 96)
    print("【3】同一子目是否同时出现新旧两个码")
    for label, old, new in PAIRS:
        if old == new:
            continue
        rows = con.execute(
            "select distinct a.定额编号 from consumption a join consumption b "
            "on a.定额编号=b.定额编号 "
            "where a.名称 like ? and b.名称 like ?", (old + "%", new + "%")).fetchall()
        print("   %-16s 同时引新旧码的子目 = %d %s"
              % (label, len(rows), [r[0] for r in rows[:5]]))

    print()
    print("=" * 96)
    print("【4】B{2320} 同码两名：各自被引用情况")
    for name, price in con.execute(
            "select 名称, 价格 from material_price where 名称 like 'B{2320}%' group by 名称, 价格"):
        n = con.execute("select count(*) from consumption where 名称=?",
                        (name,)).fetchone()[0]
        print("   %-40s 价=%-9s 被消耗量引用=%-3d" % ((name or "")[:38], price, n))

    print()
    print("=" * 96)
    print("【5】疑似截断的 B 码（{228} / {242} 这类少一位）")
    for pat in ("B{228}%", "B{242}%"):
        rows = con.execute("select 名称, count(*) from consumption where 名称 like ? "
                           "group by 名称", (pat,)).fetchall()
        for n, c in rows:
            print("   %-46s %d" % ((n or "")[:44], c))
    con.close()
    return 0


if __name__ == "__main__":
    import os
    os.environ.setdefault("PYTHONUTF8", "1")
    raise SystemExit(main())
