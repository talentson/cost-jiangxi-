# -*- coding: utf-8 -*-
"""比对 GBQ4(GrandSoft) 与 GCCP(Glodon) 两套 2017 江西定额库（只读）。

若两者文件集合/大小/头字节不同，说明 GBQ4 那份可能是老格式（明文材料名），
可直接解析出消耗量。
输出 _recon/cmp_two_db.txt
"""
from __future__ import annotations

import hashlib
import io
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

A = (r"D:\Program Files (x86)\GrandSoft\数据库\江西\定额库\江西2017序列定额"
     r"\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据")
B = (r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额"
     r"\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据")
OUT = r"D:\dsh\计价软件\_recon"


def listing(root):
    d = {}
    if not os.path.isdir(root):
        return d
    for dp, _dns, fns in os.walk(root):
        for fn in fns:
            p = os.path.join(dp, fn)
            try:
                d[fn] = (os.path.getsize(p), p)
            except Exception:
                pass
    return d


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    la, lb = listing(A), listing(B)
    p("GBQ4(GrandSoft)  %s" % A)
    p("  文件 %d 个，合计 %d 字节" % (len(la), sum(v[0] for v in la.values())))
    p("GCCP(Glodon)     %s" % B)
    p("  文件 %d 个，合计 %d 字节" % (len(lb), sum(v[0] for v in lb.values())))

    p("\n%-34s %12s %12s  %s" % ("文件名", "GBQ4", "GCCP", "判定"))
    p("-" * 84)
    for fn in sorted(set(la) | set(lb)):
        sa = la.get(fn, (None, None))[0]
        sb = lb.get(fn, (None, None))[0]
        if sa is None:
            tag = "仅 GCCP"
        elif sb is None:
            tag = "仅 GBQ4"
        elif sa == sb:
            tag = "同大小"
        else:
            tag = "大小不同"
        p("%-34s %12s %12s  %s" % (fn, sa, sb, tag))

    # 逐文件比对 md5 与头 32 字节
    p("\n" + "=" * 84)
    p("同名文件 md5 与头部比对")
    p("=" * 84)
    for fn in sorted(set(la) & set(lb)):
        pa, pb = la[fn][1], lb[fn][1]
        ha = hashlib.md5(open(pa, "rb").read()).hexdigest()
        hb = hashlib.md5(open(pb, "rb").read()).hexdigest()
        same = "相同" if ha == hb else "不同"
        p("\n%s  md5 %s" % (fn, same))
        p("   GBQ4 %s  %s" % (ha[:16], open(pa, "rb").read(32).hex(" ")))
        p("   GCCP %s  %s" % (hb[:16], open(pb, "rb").read(32).hex(" ")))

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "cmp_two_db.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
