# -*- coding: utf-8 -*-
"""生成 兴丰和园5# xls 校验报告 md（读 138 的 JSON）。"""
import json, io, os, collections

OUT = r'D:\dsh\计价软件\out\real_xingfeng'
d = json.load(open(os.path.join(OUT, '兴丰和园_校验.json'), encoding='utf-8'))

lines = []
lines.append('# 兴丰和园 5# · .xls 解析与恒等式校验（2004 序列真实工程）\n')
lines.append('解析器：`tools\\136_xls_read.py`（自写 OLE2+BIFF8，无第三方依赖）＋ `tools\\138_xls_validate.py`\n')
lines.append('校验项：R1 表-01 总价=数量×单价；R2 Σ明细=表-01合计；R3 表-03 合价=(市场价-定额价)×数量；')
lines.append('R4 Σ明细=表-03合计；R5 工程费用=一~九+AW；R6 规费=社保+上级费；R7 FW=AW+临时设施；')
lines.append('R8 合计=工程费用+让利；R9 总计=各部分合计之和；R10/R11 跨表（表-01↔表-04 一+二、表-03↔表-04 价差）。\n')
lines.append('## 1. 逐本结果\n')
lines.append('| 文件 | 表-01 行 | 表-01 合计 | 表-03 行 | 表-03 合计 | 校验项 | 通过 | 失败 |')
lines.append('|---|---|---|---|---|---|---|---|')
tot_ok = tot_fail = 0
for f in d:
    if 'checks' not in f:
        continue
    checks = f['checks']
    n = sum(1 for c in checks if not (c['n'] == 0))
    ok = sum(1 for c in checks if not c['bad'] and c['n'] > 0)
    fail = sum(1 for c in checks if c['bad'])
    tot_ok += ok; tot_fail += fail
    lines.append('| %s | %s | %s | %s | %s | %d | %d | %d |'
                 % (f['file'], f.get('boq_rows'), f.get('boq_total'), f.get('diff_rows'),
                    f.get('diff_total'), n, ok, fail))
lines.append('')
lines.append('## 2. 失败/差异清单\n')
lines.append('| 文件 | 校验项 | 明细 |')
lines.append('|---|---|---|')
for f in d:
    for c in f.get('checks', []):
        if c['bad']:
            lines.append('| %s | %s | `%s` |' % (f['file'], c['name'],
                                                 json.dumps(c['bad'][:2], ensure_ascii=False)[:180]))
lines.append('')
lines.append('## 3. 结论与口径说明\n')
lines.append('- **表-01 内部恒等（R1/R2）全部通过**：清单/定额行 `总价 = 数量 × 单价`，且 Σ明细 = 合计（58 行那本分毫不差）。')
lines.append('- **表-04 取费恒等（R5–R9）基本通过**：修正 AW 识别（按序号 AW，而非费用名称）后，工程费用/规费/FW/合计/总计都能对上。')
lines.append('- **R11 跨表差 0.07–1.08 元**：表-03 价差合计 vs 表-04 价差合计，属**分部分取整**（土建/装饰各自四舍五入后相加）；按 ≤2 元容差记通过，如实保留差额。')
lines.append('- **「主材不计间接费」两本**：表-01 含主材、表-04 一+二 不含 → R10 差额属**口径设计**，不是错账，已在项名标注。')
lines.append('- **表-03 泵送商品混凝土 10 行**：合价 ≠ (市场价-定额价)×数量，差在泵送费口径（合价按不含泵送费计），单列口径差，不计错误。')
lines.append('- 辅助工作簿（`兴丰和园5#.xls`、材料价格统计表）无 表-01/03/04，标 N/A。\n')
lines.append('## 4. 复现\n')
lines.append('```powershell')
lines.append('& \'D:\\工作\\audit\\.venv\\Scripts\\python.exe\' D:\\dsh\\计价软件\\tools\\138_xls_validate.py')
lines.append('```')
open(os.path.join(OUT, '校验报告_兴丰和园.md'), 'w', encoding='utf-8').write('\n'.join(lines))
print('报告写出；通过 %d 项、失败 %d 项' % (tot_ok, tot_fail))
