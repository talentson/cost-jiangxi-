# -*- coding: utf-8 -*-
"""看 sz2006 消耗量行里到底有什么：名称/单价/数量/金额，抽 3 条定额。"""
import re, struct, os

D = r"D:\工作\sjms2010\sz2006"
SENT = b'\x05J\xbb\xf9\xbc\xdb'
L = 0xa8


def gbk(b):
    try:
        t = b.decode('gbk')
    except Exception:
        return None
    return t if t and all(ord(c) >= 32 for c in t) else None


def sstr(rec, off):
    if off >= len(rec):
        return None
    ln = rec[off]
    if ln == 0 or off + 1 + ln > len(rec):
        return None
    return gbk(rec[off + 1:off + 1 + ln])


shown = 0
for fn in sorted(os.listdir(D)):
    if not fn.lower().endswith('.des'):
        continue
    data = open(os.path.join(D, fn), 'rb').read()
    hits = [m.start() for m in re.finditer(re.escape(b'\x03dx'), data)] + [len(data)]
    for i in range(len(hits) - 1):
        rec = data[hits[i]:hits[i + 1]]
        fs = rec.find(SENT)
        if fs < 0:
            continue
        code = sstr(rec, 0x18) or sstr(rec, 0x2c)
        name = None
        for off in (0x42, 0x43, 0x41):
            t = sstr(rec, off)
            if t and any('\u4e00' <= c <= '\u9fff' for c in t):
                name = t
                break
        base = struct.unpack_from('<d', rec, fs + 0x5e)[0]
        rows = []
        miss = 0
        for r in range(fs + 7 * L, len(rec) - 8, L):
            ln = rec[r + 81] if r + 81 < len(rec) else 0
            nm = gbk(rec[r + 82:r + 82 + ln]) if 1 <= ln <= 40 else None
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
            rows.append((nm, round(price, 4), round(qty, 4), round(price * qty, 2)))
        if not rows:
            continue
        print("=" * 90)
        print("%s / %s  %s [%s]  基价=%.2f  行数=%d" % (fn, code, name, sstr(rec, 0xc3), base, len(rows)))
        for r in rows:
            print("   名称=%-22r 单价=%-10s 数量=%-10s 金额=%s" % (r[0], r[1], r[2], r[3]))
        print("   Σ=%.2f" % round(sum(x[3] for x in rows), 2))
        shown += 1
        if shown >= 3:
            raise SystemExit(0)
