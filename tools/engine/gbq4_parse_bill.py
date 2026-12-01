# -*- coding: utf-8 -*-
"""解析 GBQ4 清单库（6 套）：清单编码 / 名称 / 计量单位 / 工程量计算规则 / 项目特征 / 工作内容。

索引格式：i32 id | 1B len + 编码ASCII | i32 | i32 数据偏移
数据格式：1B len + 名称GBK | 1B len + 单位 | u32 规则长度 + 规则GBK
          | u32 特征数 n + n×(u32 序号 | 1B len + 特征名)
          | u32 id | u32 len + 工作内容GBK | ...
"""
from __future__ import annotations

import csv
import io
import os
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

BASE = r"D:\Program Files (x86)\GrandSoft\数据库\江西\清单库"
OUTDIR = r"D:\dsh\计价软件\out"
RECON = r"D:\dsh\计价软件\_recon"


def ok(s: str) -> bool:
    return bool(s) and all(c.isprintable() for c in s)


def read_index(fn):
    d = open(fn, "rb").read()
    rows, i, n = [], 0, len(d)
    while i + 13 <= n:
        rid = struct.unpack_from("<i", d, i)[0]; i += 4
        ln = d[i]; i += 1
        if not (1 <= ln <= 40) or i + ln + 8 > n:
            break
        code = d[i:i + ln]; i += ln
        i += 4
        off = struct.unpack_from("<i", d, i)[0]; i += 4
        try:
            rows.append((rid, code.decode("ascii"), off))
        except Exception:
            break
    return rows


def gbk(seg, i, ln):
    if ln <= 0 or i + ln > len(seg):
        return None
    try:
        s = seg[i:i + ln].decode("gbk")
    except Exception:
        return None
    return s if ok(s) else None


def parse_record(seg):
    """返回 (名称, 单位, 规则, [特征], [工作内容])"""
    if len(seg) < 6:
        return None
    ln = seg[0]
    name = gbk(seg, 1, ln)
    if not name:
        return None
    p = 1 + ln
    unit = ""
    if p < len(seg):
        ul = seg[p]
        if 1 <= ul <= 12:
            u = gbk(seg, p + 1, ul)
            if u and len(u) <= 8:
                unit = u
                p = p + 1 + ul
    # 规则：u32 长度 + GBK
    rule = ""
    if p + 4 <= len(seg):
        rl = struct.unpack_from("<I", seg, p)[0]
        if 4 <= rl <= 3000 and p + 4 + rl <= len(seg):
            r = gbk(seg, p + 4, rl)
            if r and any("\u4e00" <= c <= "\u9fff" for c in r):
                rule = r
                p = p + 4 + rl
    # 项目特征：u32 特征数 n + n×(u32 序号 | 1B len + 特征名 | 特征值占位)
    # 规则字段与特征数之间常有 2 字节填充，逐个偏移试探。
    feats = []
    for delta in range(0, 7):
        q = p + delta
        if q + 4 > len(seg):
            continue
        nf = struct.unpack_from("<I", seg, q)[0]
        if not (1 <= nf <= 30):
            continue
        q += 4
        tmp, good = [], True
        for _ in range(nf):
            if q + 4 > len(seg):
                good = False
                break
            q += 4
            if q >= len(seg):
                good = False
                break
            fl = seg[q]
            if not (1 <= fl <= 60):
                good = False
                break
            f = gbk(seg, q + 1, fl)
            if not f or not any("\u4e00" <= c <= "\u9fff" for c in f):
                good = False
                break
            tmp.append(f)
            q = q + 1 + fl
            k2, cnt = q, 0
            while k2 < len(seg) and seg[k2] == 0 and cnt < 40:
                k2 += 1
                cnt += 1
            q = k2
        if good and tmp:
            feats = tmp
            p = q
            break
    # 工作内容
    works = []
    q = p
    while q + 8 <= len(seg):
        wid = struct.unpack_from("<I", seg, q)[0]
        wl = struct.unpack_from("<I", seg, q + 4)[0]
        if 100 <= wid <= 100000 and 1 <= wl <= 80 and q + 8 + wl <= len(seg):
            w = gbk(seg, q + 8, wl)
            if w and any("\u4e00" <= c <= "\u9fff" for c in w):
                works.append(w)
                q = q + 8 + wl
                continue
        q += 1
        if len(works) >= 12:
            break
    return name, unit, rule, feats, works


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    libs = []
    for d0 in sorted(os.listdir(BASE)):
        sub = os.path.join(BASE, d0, "数据")
        if os.path.exists(os.path.join(sub, "清单索引.Index")):
            libs.append((d0, sub))
    p("清单库套数：%d" % len(libs))

    all_rows = []
    for name, sub in libs:
        idx = read_index(os.path.join(sub, "清单索引.Index"))
        data = open(os.path.join(sub, "清单数据.dat"), "rb").read()
        n_ok = n_rule = n_feat = 0
        for k, (rid, code, off) in enumerate(idx):
            end = idx[k + 1][2] if k + 1 < len(idx) else len(data)
            if not (0 <= off < end <= len(data)):
                continue
            r = parse_record(data[off:end])
            if not r:
                continue
            nm, unit, rule, feats, works = r
            n_ok += 1
            if rule:
                n_rule += 1
            if feats:
                n_feat += 1
            all_rows.append((name, code, nm, unit, rule, "/".join(feats), "/".join(works)))
        p("\n[%s] 索引 %d 条；解析成功 %d；有计算规则 %d；有项目特征 %d"
          % (name, len(idx), n_ok, n_rule, n_feat))
        for r in all_rows[-3:]:
            p("   %s %s | %s | 规则:%s | 特征:%s | 工作:%s"
              % (r[1], r[2], r[3], (r[4] or "")[:34], (r[5] or "")[:22], (r[6] or "")[:22]))

    p("\n合计清单项目 %d 条" % len(all_rows))
    os.makedirs(OUTDIR, exist_ok=True)
    fp = os.path.join(OUTDIR, "gbq4_bill_items.csv")
    with open(fp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["清单库", "清单编码", "清单名称", "计量单位",
                    "工程量计算规则", "项目特征", "工作内容"])
        w.writerows(all_rows)
    p("已写出 %s" % fp)
    os.makedirs(RECON, exist_ok=True)
    open(os.path.join(RECON, "gbq4_bill.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
