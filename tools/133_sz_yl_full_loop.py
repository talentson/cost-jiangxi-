# -*- coding: utf-8 -*-
"""sz2006 / yl2006 消耗量行解析（行距 0xa8，单价@+94，数量@+110，名称@+81），并跑闭环。

依据（2026-11-09 实测，szde01）：
  - 记录标记：sz=\\x03dx，yl=\\x02ex/\\x02ey；
  - 费用表：J基价 哨兵 + 7 块 × 0xa8，基价在 +0x5e；
  - 消耗量行：从 哨兵+7*0xa8 起，**行距 0xa8**，单价 +94、数量 +110、名称长度+GBK 在 +81；
  - Σ(单价×数量) = 基价：sz 545/556 通过（试验），本脚本全库验证。
"""
import re, struct, os, csv, sys

OUT = r'D:\dsh\计价软件\out\sjms修复'
os.makedirs(OUT, exist_ok=True)
SENT = b'\x05J\xbb\xf9\xbc\xdb'
L = 0xa8
JOBS = [
    (r'D:\工作\sjms2010\sz2006', [b'\x03dx'], 'sz2006'),
    (r'D:\工作\sjms2010\yl2006', [b'\x02ex', b'\x02ey'], 'yl2006'),
]


def gbk(b):
    try:
        t = b.decode('gbk')
    except Exception:
        return None
    return t if t and all(ord(c) >= 32 for c in t) else None


def rec_fields(rec):
    fs = rec.find(SENT)
    if fs < 0 or fs + 0x5e + 8 > len(rec):
        return None
    fee = {}
    names = ['基价', '人工费', '材料费', '机械费', '其他', '主材', '设备']
    for k, nm in enumerate(names):
        off = fs + 0x5e + k * L
        if off + 8 <= len(rec):
            v = struct.unpack_from('<d', rec, off)[0]
            if v == v and abs(v) < 1e12:
                fee[nm] = round(v, 2)
    # 编号/名称/单位：复用 sjms-re 的固定槽位逻辑
    def sstr(off):
        if off >= len(rec):
            return None
        ln = rec[off]
        if ln == 0 or off + 1 + ln > len(rec):
            return None
        return gbk(rec[off + 1:off + 1 + ln])
    code = sstr(0x18) or sstr(0x2c)
    name = None
    for off in (0x42, 0x43, 0x41):
        t = sstr(off)
        if t and any('\u4e00' <= c <= '\u9fff' for c in t):
            name = t
            break
    unit = sstr(0xc3)
    # 消耗量行
    rows = []
    start = fs + 7 * L
    miss = 0
    for r in range(start, len(rec) - 8, L):
        nm = None
        ln = rec[r + 81] if r + 81 < len(rec) else 0
        if 1 <= ln <= 40:
            nm = gbk(rec[r + 82:r + 82 + ln])
        try:
            price = struct.unpack_from('<d', rec, r + 94)[0]
            qty = struct.unpack_from('<d', rec, r + 110)[0]
        except Exception:
            break
        if not (0 < price < 1e6 and 0 < qty < 1e6):
            miss += 1
            if miss >= 3:
                break
            continue
        if nm and not any('\u4e00' <= c <= '\u9fff' for c in nm):
            nm = None
        rows.append((nm or '', round(price, 6), round(qty, 6), round(price * qty, 2)))
    return dict(code=code, name=name, unit=unit, fee=fee, rows=rows)


summary = []
for d, markers, tag in JOBS:
    out_rows = []
    nrec = nloop = 0
    for fn in sorted(os.listdir(d)):
        if not fn.lower().endswith('.des'):
            continue
        data = open(os.path.join(d, fn), 'rb').read()
        for mk in markers:
            hits = [m.start() for m in re.finditer(re.escape(mk), data)] + [len(data)]
            for i in range(len(hits) - 1):
                rec = data[hits[i]:hits[i + 1]]
                f = rec_fields(rec)
                if not f or not f['rows'] or '基价' not in f['fee']:
                    continue
                nrec += 1
                tot = round(sum(x[3] for x in f['rows']), 2)
                base = f['fee']['基价']
                diff = round(tot - base, 2)
                ok = '通过' if abs(diff) <= max(0.02, abs(base) * 0.0005) else '不通过'
                nloop += 1
                out_rows.append([tag, fn, mk.decode('latin1'), f['code'], (f['name'] or '')[:34],
                                 f['unit'], base, len(f['rows']), tot, diff, ok,
                                 ' / '.join('%s×%s' % (x[1], x[2]) for x in f['rows'][:4])])
    p = os.path.join(OUT, '%s_闭环_行解析.csv' % tag)
    with open(p, 'w', encoding='utf-8-sig', newline='') as fo:
        w = csv.writer(fo)
        w.writerow(['库', '文件', '标记', '编号', '名称', '单位', '基价', '行数', 'Σ(单价×数量)',
                    '差额', '判定', '前4行(单价×数量)'])
        w.writerows(out_rows)
    # 去重：同一 (文件,编号) 取行数最多的一条（换算变体/重复记录里取完整的那条）
    best = {}
    for r in out_rows:
        key = (r[1], r[3])
        if key not in best or int(r[7]) > int(best[key][7]):
            best[key] = r
    ded = list(best.values())
    ok = sum(1 for r in ded if r[10] == '通过')
    summary.append((tag, len(ded), ok))
    print('%s：记录 %d（去重后 %d），闭环通过 %d = %.1f%%' % (tag, nloop, len(ded), ok, 100.0 * ok / len(ded) if ded else 0))
print(summary)
