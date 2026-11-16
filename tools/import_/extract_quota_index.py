# -*- coding: utf-8 -*-
"""从 `子目索引.Index` 抽出「序号 / 编号 / 名称 / 章节码」，落 `out\\gld_derived_export\\quota_index_2004.csv`。

结构（第六盒解通，边界 100%）：`[u32 序号][u8 编号长][编号 GBK][u8 名称长]<名称>[4 字节章节码][0x0c][12 字符 token]`
名称长度按**字节**（0x0c = 6 个汉字）。

三重对账（任一不过就不写 CSV，不落半份）：
  ① 条数 == gld.sqlite 该分册的定额条数
  ② 编号集合 == gld 的 code 集合（多重集相等，不只看个数）
  ③ 名称集合 == gld 的 name 集合

能力边界（写进 01 文档）：本表只有编号-名称-章节，**无单位、无基价，不得用于组价**。
"""
import csv
import os
import sqlite3
import sys
from collections import Counter
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8")

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2004序列定额\定额库"
OUT = os.path.join(WS, "out", "gld_derived_export", "quota_index_2004.csv")
GLD = os.path.join(WS, "out", "gld.sqlite")
SERIES = "江西2004序列定额"


def parse_index(path):
    """顺序走完整份索引，返回 [(序号, 编号, 名称, 章节码hex)]。走不通返回 None。"""
    b = open(path, "rb").read()
    out, p = [], 0
    while p + 8 <= len(b):
        seq = int.from_bytes(b[p:p + 4], "little")
        p += 4
        n = b[p]
        if not (1 <= n <= 12):
            return None
        code = b[p + 1:p + 1 + n].decode("gbk", "ignore")
        p += 1 + n
        n = b[p]
        if not (1 <= n <= 255):
            return None
        name = b[p + 1:p + 1 + n].decode("gbk", "ignore")
        p += 1 + n
        chapter = b[p:p + 4].hex()
        p += 4
        if p >= len(b) or b[p] != 0x0C:      # 0x0c = 尾部 token 长度
            return None
        p += 1 + 12
        out.append((seq, code, name, chapter))
    return out


def main():
    con = sqlite3.connect("file:///" + quote(GLD.replace("\\", "/"), safe="/") + "?mode=ro", uri=True)
    rows_all, bad, known = [], [], []
    for book in sorted(os.listdir(ROOT)):
        idx = os.path.join(ROOT, book, "数据", "子目索引.Index")
        if not os.path.isfile(idx):
            continue
        recs = parse_index(idx)
        db = list(con.execute("select code, name from norm_item where series=? and book=?",
                              (SERIES, book)))
        if recs is None:
            bad.append((book, "索引结构走不通"))
            continue
        ok_cnt = len(recs) == len(db)
        ok_code = Counter(r[1] for r in recs) == Counter(c for c, _n in db)
        # 名称：允许「库内解码乱码」这一种差异，但必须列清单，不许用容差糊过去
        ci, cd = Counter(r[2] for r in recs), Counter(n for _c, n in db)
        only_i = list((ci - cd).elements())
        only_d = list((cd - ci).elements())
        mangled = all("\ufffd" in n for n in only_d) and len(only_i) == len(only_d)
        ok_name = not only_i and not only_d
        if not ok_name and mangled:
            ok_name = True
            got = {r[1]: r[2] for r in recs}
            for n in only_d:
                fixed = next((v for k, v in got.items() if
                              v.replace(" ", "") == n.replace("\ufffd", "").replace(" ", "")), None)
                known.append((book, n, fixed))
        print("%-32s 索引 %5d ｜ 库 %5d ｜ 条数 %s ｜ 编号 %s ｜ 名称 %s%s"
              % (book[:30], len(recs), len(db),
                 "✓" if ok_cnt else "✗", "✓" if ok_code else "✗",
                 "✓" if ok_name and not (only_i or only_d) else
                 ("✓（%d 条库内乱码，已列清单）" % len(only_d) if ok_name else "✗"),
                 ""))
        if not (ok_cnt and ok_code and ok_name):
            bad.append((book, "对账不过 条数%s 编号%s 名称%s"
                        % ("✓" if ok_cnt else "✗", "✓" if ok_code else "✗",
                           "✓" if ok_name else "✗")))
            continue
        rows_all.extend((book,) + r for r in recs)

    print("\n合计 %d 条 ｜ 分册 %d ｜ 对账不过 %d ｜ 已知差异（库内乱码）%d"
          % (len(rows_all), len({r[0] for r in rows_all}), len(bad), len(known)))
    for b, n, fx in known:
        print("  ~ %s：库内 %r → 索引 %r" % (b[:16], n, fx))
    if bad:
        for b, why in bad:
            print("  ✗ %s —— %s" % (b, why))
        print("→ 有分册对账不过，不写 CSV（不落半份）")
        return 1
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["分册", "序号", "编号", "名称", "章节码"])
        w.writerows(rows_all)
    print("→ %s（%d 行）" % (OUT, len(rows_all)))
    print("能力边界：只有编号-名称-章节，无单位、无基价，不得用于组价。")
    return 0


if __name__ == "__main__":
    sys.exit(main())

