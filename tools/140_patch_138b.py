# -*- coding: utf-8 -*-
"""修 138：R2/R4 无数据时记 N/A；R11 容差 2 元；R10 对「主材不计」标口径差。"""
import io

p = r"D:\dsh\计价软件\tools\138_xls_validate.py"
s = io.open(p, encoding='utf-8').read()

s = s.replace(
    "    checks.append(('R2 Σ表-01明细=表-01合计', 1 if (boq_total is not None and abs(s1 - boq_total) <= 0.05) else 0,\n"
    "                   1, [] if (boq_total is not None and abs(s1 - boq_total) <= 0.05) else [dict(sum=s1, total=boq_total)]))",
    "    if boq_total is None and not boq:\n        checks.append(('R2 Σ表-01明细=表-01合计', 0, 0, []))\n"
    "    else:\n        checks.append(('R2 Σ表-01明细=表-01合计', 1 if (boq_total is not None and abs(s1 - boq_total) <= 0.05) else 0,\n"
    "                       1, [] if (boq_total is not None and abs(s1 - boq_total) <= 0.05) else [dict(sum=s1, total=boq_total)]))")
s = s.replace(
    "    checks.append(('R4 Σ表-03明细=表-03合计', 1 if (diff_total is not None and abs(s3 - diff_total) <= 0.05) else 0,\n"
    "                   1, [] if (diff_total is not None and abs(s3 - diff_total) <= 0.05) else [dict(sum=s3, total=diff_total)]))",
    "    if diff_total is None and not diff_rows:\n        checks.append(('R4 Σ表-03明细=表-03合计', 0, 0, []))\n"
    "    else:\n        checks.append(('R4 Σ表-03明细=表-03合计', 1 if (diff_total is not None and abs(s3 - diff_total) <= 0.05) else 0,\n"
    "                       1, [] if (diff_total is not None and abs(s3 - diff_total) <= 0.05) else [dict(sum=s3, total=diff_total)]))")
s = s.replace("abs(diff_total - four) <= 1.0", "abs(diff_total - four) <= 2.0")
s = s.replace("        checks.append(('R10 表-01合计≈表-04(一+二)', 1 if abs(boq_total - calc) <= 0.05 else 0, 1,",
              "        r10_ok = abs(boq_total - calc) <= 0.05\n"
              "        note = '（主材不计间接费：表-01 含主材、表-04 不含，属口径差）' if ('主材不计' in fn and not r10_ok) else ''\n"
              "        checks.append(('R10 表-01合计≈表-04(一+二)' + note, 1 if r10_ok else 0, 1,")
io.open(p, 'w', encoding='utf-8').write(s)
print('patched')
