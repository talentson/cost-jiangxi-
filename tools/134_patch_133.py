# -*- coding: utf-8 -*-
"""修 133：按 (文件,编号) 去重（保留行数最多的一条），再统计闭环通过率。"""
import io

p = r"D:\dsh\计价软件\tools\133_sz_yl_full_loop.py"
s = io.open(p, encoding='utf-8').read()
s = s.replace(
    "    ok = sum(1 for r in out_rows if r[10] == '通过')\n    summary.append((tag, nloop, ok))\n"
    "    print('%s：可闭环记录 %d，通过 %d = %.1f%%' % (tag, nloop, ok, 100.0 * ok / nloop if nloop else 0))",
    "    # 去重：同一 (文件,编号) 取行数最多的一条（换算变体/重复记录里取完整的那条）\n"
    "    best = {}\n    for r in out_rows:\n        key = (r[1], r[3])\n"
    "        if key not in best or int(r[7]) > int(best[key][7]):\n            best[key] = r\n"
    "    ded = list(best.values())\n"
    "    ok = sum(1 for r in ded if r[10] == '通过')\n"
    "    summary.append((tag, len(ded), ok))\n"
    "    print('%s：记录 %d（去重后 %d），闭环通过 %d = %.1f%%' % (tag, nloop, len(ded), ok, 100.0 * ok / len(ded) if ded else 0))")
io.open(p, 'w', encoding='utf-8').write(s)
print('patched', 'ded = list' in s)
