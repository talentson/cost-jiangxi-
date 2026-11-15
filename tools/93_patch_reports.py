# -*- coding: utf-8 -*-
"""修 84/85 的册级放行统计（用 Python 改，避免 PowerShell 转义坑）。"""
import io

p84 = r"D:\dsh\计价软件\tools\84_gate_v8_report.py"
s = io.open(p84, encoding='utf-8').read()
s = s.replace(
    "rate_all = round(100.0 * tot['bad'] / (tot['ok'] + tot['bad']), 1)",
    "n_rel = sum(1 for d in books.values() if (d['ok'] + d['bad']) and 100.0 * d['bad'] / (d['ok'] + d['bad']) <= 5.0)\n"
    "rate_all = round(100.0 * tot['bad'] / (tot['ok'] + tot['bad']), 1)")
s = s.replace(
    "% (tot['n'], tot['ok'], tot['bad'], tot['lim'], rate_all))",
    "% (tot['n'], tot['ok'], tot['bad'], tot['lim'], rate_all, n_rel, len(books) - n_rel))")
s = s.replace("**9 册全部降级待核实** |", "**放行 %d 册 / 降级 %d 册** |")
io.open(p84, 'w', encoding='utf-8').write(s)
print('84 patched', 'n_rel' in s)

p85 = r"D:\dsh\计价软件\tools\85_report_final.py"
t = io.open(p85, encoding='utf-8').read()
anchor = "head = open(os.path.join(OUT, '_gate_head.md'), encoding='utf-8').read()"
add = (
    "\njud = list(csv.DictReader(open(os.path.join(OUT, '抽检_v8', '判决表.csv'), encoding='utf-8-sig')))\n"
    "_bk = collections.defaultdict(lambda: [0, 0])\n"
    "for _r in jud:\n"
    "    if _r['样本组'] != '门禁':\n"
    "        continue\n"
    "    _b = _bk[_r['册']]\n"
    "    if _r['判决'] == '数据正确':\n"
    "        _b[0] += 1\n"
    "    elif _r['判决'] == '数据错误':\n"
    "        _b[1] += 1\n"
    "n_rel = sum(1 for _o, _b2 in _bk.items() if (_b2[0] + _b2[1]) and 100.0 * _b2[1] / (_b2[0] + _b2[1]) <= 5.0)\n")
if 'n_rel = sum' not in t:
    t = t.replace(anchor, anchor + add)
t = t.replace(
    "sec.append('- 门禁口径：数据错误率 ≤5% 放行；方法受限不计失败。**9 册全部未过线**（15.4%–83.3%），全部**降级待核实**。')",
    "sec.append('- 门禁口径：数据错误率 ≤5% 放行；方法受限不计失败。**放行 %d 册、降级 %d 册**；降级册数据错误率 28.6%%–83.3%%。' % (n_rel, len(_bk) - n_rel))")
io.open(p85, 'w', encoding='utf-8').write(t)
print('85 patched', 'n_rel' in t)
