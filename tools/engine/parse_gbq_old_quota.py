# -*- coding: utf-8 -*-
"""旧序列定额库（2004/2006 序列）子目名称+单位解析（GBK 明文，双策略并集）。

策略 A：记录内 `<名称>\x04<单位>\x00`（多数条目）；
策略 B：仅 `<名称>`（无单位）——要求名称含空格且中文 ≥3 字；
两策略结果按「清洗后名称」去重，优先保留带单位的。

编号在 `子目索引.GSP` 内为密文，这里用 `<book>-序号` 占位。

用法：
    python tools/engine/parse_gbq_old_quota.py --lib "江西省市政工程预算定额及单位估价表(2006)" --book 市政2006
"""
from __future__ import annotations

import argparse
import glob
import os
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOTS = [
    r"D:/Program Files/Glodon/数据库30.0/江西/定额库",
    r"D:/Program Files (x86)/GrandSoft/数据库/江西/定额库",
]
DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
CTRL = re.compile(r"[\x00-\x1f\x7f]")
UNIT_OK = re.compile(
    r"^(10|100|1000)?(m|m2|m3|㎡|m²|m³|km|t|kg|个|座|处|套|台|组|根|株|棵|只|条|块|樘|次|项|元|株|m\.?)$")


def clean_name(text: str) -> str:
    t = CTRL.sub("", text or "")
    m = re.search(r"[\u4e00-\u9fff]", t)
    if not m:
        return ""
    t = re.sub(r"^[^\u4e00-\u9fff]+", "", t[m.start():])
    t = t.strip(" ,，、.!！·:：;；")
    # 去掉「嚅葮/」「x\y」这类混入前缀：前 8 字里出现 / \ 时，从其后重新取
    mm = re.match(r"^.{1,8}?[/\\](.+)$", t)
    if mm and len(re.findall(r"[\u4e00-\u9fff]", mm.group(1))) >= 3:
        t = re.sub(r"^[^\u4e00-\u9fff]+", "", mm.group(1))
        t = t.strip(" ,，、.!！·:：;；")
    return t


def dat_files(lib: str) -> list[str]:
    out: list[str] = []
    for root in ROOTS:
        out.extend(sorted(glob.glob(os.path.join(root, "*", "定额库", lib, "数据", "子目数据*.dat"))))
    return list(dict.fromkeys(out))


def parse_file(path: str, best: dict[str, str]) -> None:
    b = open(path, "rb").read()
    for seg in b.split(b"\x00"):
        seg_txt = seg.decode("gb18030", "ignore")
        unit = ""
        if b"\x04" in seg:
            left, right = seg.rsplit(b"\x04", 1)
            seg_txt = left.decode("gb18030", "ignore")
            unit = CTRL.sub("", right.decode("gb18030", "ignore")).strip()[:14]
            mu = re.search(r"(10|100|1000)?(m2|m3|m|㎡|m²|m³|km|t|kg|个|座|处|套|台|组|根|株|棵|只|条|块|樘|次|项|元)", unit)
            unit = mu.group(0) if mu else ""
            if unit and not UNIT_OK.match(unit):
                unit = ""
        nm = clean_name(seg_txt)
        if not unit:                        # 名称尾部粘连的单位（如「亭廊 树皮屋面m2」）
            m2 = re.search(r"(10|100|1000)?(m2|m3|m)[a-z0-9]*\s*$", nm)
            if m2 and len(nm) > len(m2.group(0)) + 3:
                unit = m2.group(0).strip()
                nm = nm[:m2.start()].strip()
        if len(re.findall(r"[\u4e00-\u9fff]", nm)) < 3 or len(nm) > 60:
            continue
        if not unit and " " not in nm:
            continue
        old = best.get(nm)
        if old is None or (not old and unit):
            best[nm] = unit


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lib", required=True)
    ap.add_argument("--book", required=True)
    a = ap.parse_args()
    files = dat_files(a.lib)
    if not files:
        print("未找到数据文件：", a.lib)
        return 2
    best: dict[str, str] = {}
    for f in files:
        parse_file(f, best)
    rows = sorted(best.items())
    con = sqlite3.connect(DB)
    con.execute("DELETE FROM quota_book_ocr WHERE 书=?", (a.book,))
    con.executemany(
        "INSERT INTO quota_book_ocr(书,册,页,编号,名称,单位) VALUES (?,'',0,?,?,?)",
        [(a.book, "%s-%04d" % (a.book, i + 1), n, u) for i, (n, u) in enumerate(rows)])
    con.commit()
    con.close()
    withu = sum(1 for _, u in rows if u)
    print("%s 入库 %d 条（带单位 %d，源文件 %d）；示例 %s"
          % (a.book, len(rows), withu, len(files), rows[:2]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
