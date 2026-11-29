# -*- coding: utf-8 -*-
"""2017/2023 定额三费提取报告：覆盖率、分册通过率、可疑样例。"""
from __future__ import annotations

import datetime
import os
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                   "docs", "reference", "2017三费提取报告.md")


def main() -> int:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    by_book = con.execute(
        "SELECT 书, 状态, COUNT(*) FROM quota_book_fee GROUP BY 书, 状态 ORDER BY 书").fetchall()
    fees = {r[0] for r in con.execute("SELECT 编号 FROM quota_book_fee WHERE 状态='OK'")}
    items = con.execute("SELECT 定额编号, 名称 FROM std17_item_v2").fetchall()
    hit_all = hit_any = 0
    for code, _ in items:
        codes = [x.strip() for x in re.split(r"[、,，;；\s]+", str(code or "")) if x.strip()]
        n = sum(1 for x in codes if x in fees)
        hit_all += 1 if codes and n == len(codes) else 0
        hit_any += 1 if n else 0
    samples = con.execute(
        "SELECT 书, 册, 页, 编号, 基价, 人工费, 材料费, 机械费 FROM quota_book_fee "
        "WHERE 状态='SUSPECT' LIMIT 8").fetchall()
    con.close()

    lines = ["# 2017/2023 定额三费提取报告", "",
             f"- 生成时间：{datetime.datetime.now():%Y-%m-%d %H:%M}",
             "- 方法：**PDF 文本层直取**（书的文字是私有编码乱码，但数字/编号是 ASCII），",
             "  按「编号行 → 基价 → 人工费 → 材料费」取数，机械费=基价−人工−材料，",
             "  并用「人工+材料+机械=基价」自校验（±0.05）。不依赖 OCR，误差来自版式而非识别。",
             "", "## 一、分册通过率", "", "| 书 | 状态 | 条数 |", "|---|---|---|"]
    for book, status, n in by_book:
        lines.append("| %s | %s | %d |" % (book, status, n))
    ok = sum(n for _, s, n in by_book if s == "OK")
    total = sum(n for _, _, n in by_book)
    lines += ["", "**合计 %d 条，校验通过 %d（%.0f%%）**" % (total, ok, 100.0 * ok / max(total, 1)),
              "", "## 二、对 2017 条目表的覆盖", "",
              "| 口径 | 条数 | 覆盖率 |", "|---|---|---|",
              "| std17 条目总数 | %d | 100%% |" % len(items),
              "| 全部编号均命中三费 | %d | %.1f%% |" % (hit_all, 100.0 * hit_all / max(len(items), 1)),
              "| 任一编号命中三费 | %d | **%.1f%%** |" % (hit_any, 100.0 * hit_any / max(len(items), 1)),
              "", "> 对比：此前靠 OCR 抓三费仅 135 条(6.0%)；本轮文本层直取把覆盖提到 **"
              + "%.0f%%" % (100.0 * hit_any / max(len(items), 1)) + "**。",
              "", "## 三、可疑样例（自校验未过）", "",
              "| 书 | 册 | 页 | 编号 | 基价 | 人工 | 材料 | 机械 |", "|---|---|---|---|---|---|---|---|"]
    for b, v, p, no, base, lab, mat, mech in samples:
        lines.append("| %s | %s | %s | %s | %.2f | %.2f | %.2f | %.2f |"
                     % (b, v or "-", p, no, base or 0, lab or 0, mat or 0, mech or 0))
    lines += ["", "> 可疑多为安装册版式差异（编号行多行/三费行错位），可逐册调规则后再跑。"]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("写出", OUT)
    print("合计 %d，通过 %d，覆盖 %.1f%%" % (total, ok, 100.0 * hit_any / max(len(items), 1)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
