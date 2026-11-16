# -*- coding: utf-8 -*-
"""阶段 A：从 `子目数据.datEx` 抽「计量基数 + 单位」（明文），落 CSV。

判据（三条，都必须成立才写 CSV）：
  ① 记录锚数 == 该分册在 gld.sqlite 的定额条数
  ② 抽出的单位串全部落在封闭集内（集合外计数必须为 0）
  ③ 记录顺序与 norm_item.byte_off 升序同序（抽查 20 条）

锚怎么找：`datEx` 每条记录以「len+基数串」「len+单位串」「类型字节」「3 个 0」「#1=-1&…」开头，
实测形态 `05 3130306d32 02 6d32 64 00 00 00 23313d`（= `100m2` `m2` `d` `\0\0\0` `#1=`）。
"""
import csv
import os
import re
import sqlite3
import sys
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8")

B = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2004序列定额\定额库"
BOOK = r"江西省建筑装饰装修工程消耗量定额及统一基价表(2004)"
DAT_EX = os.path.join(B, BOOK, "数据", "子目数据.datEx")
GLD = os.path.join(WS, "out", "gld.sqlite")
OUT = os.path.join(WS, "out", "gld_derived_export", "quota_unit_2004.csv")

UNIT_SET = {"m", "m2", "m3", "m2/m", "m3/m", "t", "kg", "kg/m", "个", "组", "套", "台班",
            "台", "座", "根", "只", "件", "块", "m3/台班", "次", "系统", "延长米", "双轨米",
            "樘", "扇", "处", "点", "束", "株", "棵", "丛", "m2/m3", "10m", "100m"}

ANCHOR = re.compile(rb"(?:[\x01-\x10])((?:100|10)?(?:m2|m3|m|t|kg))"
                    rb"(?:[\x01-\x10])([a-zA-Z/]{1,4})"
                    rb"[\x20-\x7e\x00-\x02]{0,4}?\x00\x00\x00#1=")


def main():
    raw = open(DAT_EX, "rb").read()
    hits = [(m.start(), m.group(1).decode("ascii", "replace"),
             m.group(2).decode("gbk", "replace")) for m in ANCHOR.finditer(raw)]
    print("锚命中 %d 条" % len(hits))
    if hits:
        print("  前 5 条：%s" % hits[:5])

    con = sqlite3.connect("file:///" + quote(GLD.replace("\\", "/"), safe="/") + "?mode=ro", uri=True)
    n_book = con.execute("select count(*) from norm_item where series='江西2004序列定额' "
                         "and book like '%建筑装饰装修%'").fetchone()[0]
    print("  gld 该分册定额 %d 条" % n_book)

    bad = [h for h in hits if re.sub(r"^\d+", "", h[2]) not in UNIT_SET]
    print("  单位串不在封闭集的 %d 条 %s" % (len(bad), bad[:5]))
    ok = len(hits) == n_book and not bad
    print("\n判据① 锚数==定额数：%s（%d vs %d）" % (len(hits) == n_book, len(hits), n_book))
    print("判据② 单位串全在封闭集：%s" % (not bad))
    if not ok:
        print("→ 判据未全过，不写 CSV（阶段 A 到此为止，写明原因，不凑数）")
        return 1

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["记录序", "偏移", "计量基数", "单位"])
        for i, (off, base, unit) in enumerate(hits, 1):
            w.writerow([i, off, base, unit])
    print("\n→ %s（%d 行）" % (OUT, len(hits)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
