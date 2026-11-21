# -*- coding: utf-8 -*-
"""定额库 OCR/解析数据质量审计：标记 ok / suspect / dup，并出报告。

判定规则（保守，宁可标 suspect 也不让它污染推荐）：
- 名称含控制字符、拉丁字母 → suspect
- 中文占比 < 50% 或长度 < 3 → suspect
- 同一书内 (名称, 单位) 重复 → 后出现的标 dup
- 名称既无领域关键词、也无空格/数字 → suspect
"""
from __future__ import annotations

import datetime
import os
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
OUT = r"D:/dsh/计价软件/docs/reference/定额库数据质量.md"

DOMAIN = ("土石方|土方|石方|挖|填|夯|桩|砌|砖|石|混凝土|砼|砂浆|钢筋|钢|木|门|窗|瓦|防水|"
          "保温|抹灰|涂料|油漆|管|电缆|桥|路|涵|隧道|池|井|树|草|花|苗|运输|运距|安装|制作|"
          "拆除|刷|架|模|板|柱|梁|墙|面|层|龙骨|座|台|套|组|个|块|条|根|网|布|膜|胶|漆|笼|"
          "土|石|砖|木|钢|铁|管|缝|钉|焊|涂|铺|浇|钻|切|锯|磨|抛|压|挂|吊|绑|拧|穿|配|"
          "类土|深度|直径|厚度|标高|运距|宽度|高度")
DOM = re.compile(DOMAIN)
LATIN = re.compile(r"[A-Za-z]")


def classify(name: str, unit: str, seen: set[tuple[str, str]]) -> str:
    n = (name or "").strip()
    if not n:
        return "suspect"
    if re.search(r"[\x00-\x1f]", n):
        return "suspect"
    latin = len(LATIN.findall(n))
    if latin and latin > len(n) * 0.5:      # 名称过半是字母 → 多为编码/噪声
        return "suspect"
    cjk = len(re.findall(r"[\u4e00-\u9fff]", n))
    if cjk < 3 or cjk / max(len(n), 1) < 0.5:
        return "suspect"
    key = (n, unit or "")
    if key in seen:
        return "dup"
    seen.add(key)
    if not DOM.search(n) and " " not in n and not re.search(r"\d", n):
        return "suspect"
    return "ok"


def main() -> int:
    con = sqlite3.connect(DB)
    cols = {r[1] for r in con.execute("PRAGMA table_info(quota_book_ocr)")}
    if "质量" not in cols:
        con.execute("ALTER TABLE quota_book_ocr ADD COLUMN 质量 TEXT DEFAULT ''")
    con.execute("UPDATE quota_book_ocr SET 质量=''")
    rows = con.execute("SELECT rowid, 书, 名称, 单位 FROM quota_book_ocr ORDER BY 书, rowid").fetchall()
    seen_by_book: dict[str, set[tuple[str, str]]] = {}
    counts: dict[str, dict[str, int]] = {}
    samples: dict[str, list[str]] = {}
    for rid, book, name, unit in rows:
        q = classify(name, unit, seen_by_book.setdefault(book, set()))
        con.execute("UPDATE quota_book_ocr SET 质量=? WHERE rowid=?", (q, rid))
        d = counts.setdefault(book, {"ok": 0, "suspect": 0, "dup": 0})
        d[q] += 1
        if q != "ok" and len(samples.setdefault(book, [])) < 3:
            samples[book].append("%s（%s）" % ((name or "")[:24], unit or ""))
    con.commit()
    lines = ["# 定额库数据质量审计", "",
             f"- 生成时间：{datetime.datetime.now():%Y-%m-%d %H:%M}",
             "- 规则：控制字符/拉丁字母、中文占比<50%、长度<3、同书重复、无领域词且无空格数字 → suspect/dup",
             "", "| 库/版次 | 合计 | ok | suspect | dup |", "|---|---|---|---|---|"]
    total = {"ok": 0, "suspect": 0, "dup": 0}
    for book, d in sorted(counts.items(), key=lambda kv: -sum(kv[1].values())):
        s = sum(d.values())
        lines.append("| %s | %d | %d | %d | %d |" % (book, s, d["ok"], d["suspect"], d["dup"]))
        for k in total:
            total[k] += d[k]
    lines += ["", "**合计**：ok %d / suspect %d / dup %d（共 %d）"
              % (total["ok"], total["suspect"], total["dup"], sum(total.values())), ""]
    lines.append("## 疑似脏数据样例")
    for book, ss in list(samples.items())[:10]:
        lines.append("- **%s**：%s" % (book, "；".join(ss)))
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("写出", OUT)
    print("ok %d｜suspect %d｜dup %d" % (total["ok"], total["suspect"], total["dup"]))
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
