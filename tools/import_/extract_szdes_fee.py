# -*- coding: utf-8 -*-
"""sz2006 .des 数值层抽取（基价 / 人工 / 材料 / 机械 / 其他 / 主材 / 设备）

槽位结构（szde05 实测，2026-11-19）
==================================
数值段里每条定额是一条记录，记录内是 168 字节的槽，槽内字段：

    槽 + 0   记录/槽头（多为 02 D4 AA 或 00）
    槽 + 13  f64   —— 第 0 槽 = 基价；第 1..6 槽 = 人工/材料/机械/其他/主材/设备
                      第 7 槽起 = 人材机：本条为该人材机的单价
    槽 + 29  f64   —— 人材机数量
    槽 + 87  u8    —— 名称长度
    槽 + 88  GBK   —— 名称（人材机名，如 "A人工"）

关键闭合恒等式（自检用）
    基价 == 人工费 + 材料费 + 机械费 + 其他 + 主材 + 设备
    人工费 == 人工单价 × 人工数量      （实测 23.5 × 5.938 = 139.543）

记录边界怎么定
--------------
不用找「人材机条数 N」字段（搜过 167 个偏移、1/2 字节宽度，全不成立）。
改用闭合式：从记录起点 S 出发，第 n 个候选起点 = S + 167 + 168n ± d，
第一个满足「基价 > 0 且六项费之和 == 基价」的偏移即下一条记录。
步长实测 4,705 / 4,871 / 4,873（= 167 + 168×槽数 + 编号串造成的 ±1~2 字节）。

坑（务必保留这条判据）
    恒等式在「全 0」上平凡成立：0 == 0+0+0+0+0+0。
    所以必须要求 基价 > 0，否则会一路穿过所有空槽，链出 601 条全 0 的假记录。

用法
----
    python tools/import_/extract_szdes_fee.py --file szde05.des --selftest
    python tools/import_/extract_szdes_fee.py --file szde05.des --csv out/....csv
"""
from __future__ import annotations

import argparse
import csv
import sqlite3
import struct
import sys
from pathlib import Path

SRC = Path(r"D:\工作\sjms2010\sz2006")
QDB = Path(r"D:\dsh\计价软件\out\sjms_quota.sqlite")
SLOT = 168
FEE_NAMES = ["基价", "人工费", "材料费", "机械费", "其他", "主材费", "设备费"]
# 各文件数值段第一条记录（用已知基价定位；szde05 的 372.92 在 588045）
FIRST = {"szde05.des": 588045}


def f64(b: bytes, p: int):
    if p < 0 or p + 8 > len(b):
        return None
    v = struct.unpack_from("<d", b, p)[0]
    return v


def fees(b: bytes, p: int):
    vs = [f64(b, p + SLOT * k + 13) for k in range(7)]
    if any(v is None for v in vs):
        return None
    return vs


def closed(b: bytes, p: int, tol: float = 0.02) -> bool:
    vs = fees(b, p)
    if vs is None:
        return False
    base = vs[0]
    if base is None or base <= 0.01 or base > 2e7:
        return False
    parts = vs[1:]
    if any(v < -1e5 or v > 2e7 for v in parts):
        return False
    return abs(sum(parts) - base) <= tol


def find_next(b: bytes, S: int, max_slots: int = 120):
    for n in range(6, max_slots):
        base = S + 167 + SLOT * n
        for d in (0, -1, 1, -2, 2, -3, 3, -4, 4, -5, 5, -6, 6):
            c = base + d
            if c + SLOT * 7 > len(b):
                break
            if closed(b, c):
                return c
    return None


def walk(b: bytes, start: int, limit: int = 6000):
    chain = [start]
    S = start
    while len(chain) < limit:
        nxt = find_next(b, S)
        if nxt is None:
            break
        chain.append(nxt)
        S = nxt
    return chain


def db_base_prices(fname: str):
    if not QDB.exists():
        return []
    db = sqlite3.connect("file:%s?mode=ro" % QDB.as_posix(), uri=True)
    rows = [r[0] for r in db.execute(
        "select 基价 from quota where 库='sz2006' and 文件=? order by 记录号", (fname,))]
    db.close()
    return rows


def selftest(fname: str) -> int:
    b = (SRC / fname).read_bytes()
    start = FIRST[fname]
    chain = walk(b, start)
    print("SELFTEST %s 起点 %d → 链出记录 %d 条" % (fname, start, len(chain)))
    ok = True

    # A1 首条基价 = 372.92
    v0 = fees(b, chain[0])[0]
    print("  A1 首条基价 %.2f（期望 372.92）%s" % (v0, "PASS" if abs(v0 - 372.92) < 0.005 else "FAIL"))
    ok &= abs(v0 - 372.92) < 0.005

    # A2 人工费闭合：23.5 × 5.938 = 139.543
    p = chain[0] + SLOT * 7
    price, qty = f64(b, p + 13), f64(b, p + 29)
    man = fees(b, chain[0])[1]
    calc = price * qty
    print("  A2 人工单价×数量 = %.2f×%.3f = %.3f ｜ 人工费槽 = %.2f %s"
          % (price, qty, calc, man, "PASS" if abs(calc - man) < 0.02 else "FAIL"))
    ok &= abs(calc - man) < 0.02

    # B1 反例：去掉「基价>0」会链出全 0 假记录
    def closed_loose(p):
        vs = fees(b, p)
        if vs is None:
            return False
        return abs(sum(vs[1:]) - vs[0]) <= 0.02
    loose = [c for c in chain]
    # 从末条继续放宽条件走 40 步
    S = chain[-1]
    n0 = len(loose)
    for _ in range(40):
        for n in range(6, 120):
            c = S + 167 + SLOT * n
            if c + SLOT * 7 > len(b):
                break
            if closed_loose(c):
                loose.append(c); S = c; break
        else:
            break
    tail = [round(fees(b, c)[0], 2) for c in loose[n0:n0 + 5]]
    print("  B1 放宽判据后追加 %d 条，前 5 条基价 %s ← 全 0 即证明「必须要求基价>0」"
          % (len(loose) - n0, tail))
    ok &= all(x == 0.0 for x in tail) or len(loose) == n0

    # A3 与库内基价逐条比对
    dbv = db_base_prices(fname)
    n = min(len(dbv), len(chain))
    hit = sum(1 for i in range(n) if abs(fees(b, chain[i])[0] - dbv[i]) < 0.005)
    print("  A3 与库内 %d 条基价比对：吻合 %d %s" % (len(dbv), hit, "PASS" if n and hit / n > 0.8 else "FAIL"))
    ok &= bool(n) and hit / n > 0.8

    print("SELFTEST %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default="szde05.des")
    ap.add_argument("--csv", default="")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.file not in FIRST:
        print("数值段起点未标定：%s（需先用已知基价定位）" % a.file)
        return 2
    if a.selftest:
        return selftest(a.file)

    b = (SRC / a.file).read_bytes()
    chain = walk(b, FIRST[a.file])
    rows = []
    for i, p in enumerate(chain, 1):
        vs = fees(b, p)
        rows.append({"文件": a.file, "记录号": i, "偏移": p,
                     **{FEE_NAMES[k]: round(vs[k], 4) for k in range(7)}})
    print("%s 记录 %d 条" % (a.file, len(rows)))
    if rows:
        print("  首条 %s ｜ 末条 %s" % (rows[0], rows[-1]))
    if a.csv:
        outp = Path(a.csv)
        outp.parent.mkdir(parents=True, exist_ok=True)
        with outp.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print("  → %s" % outp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
