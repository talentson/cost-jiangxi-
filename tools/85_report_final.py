# -*- coding: utf-8 -*-
"""门禁报告收尾：收紧后严格规则数（分册）+ 结论 + 写 判定汇总_最终.md（重写版）。"""
import os, re, csv, glob, collections

OUT = r"D:\dsh\计价软件\out\std2024"
V8 = os.path.join(OUT, '各册_v8')
head = open(os.path.join(OUT, '_gate_head.md'), encoding='utf-8').read()


def clean(t):
    return re.sub(r'\s+', '', t or '')


books = []
for p in sorted(glob.glob(os.path.join(V8, '*_项目.csv'))):
    rows = list(csv.DictReader(open(p, encoding='utf-8-sig')))
    name = os.path.basename(p).replace('_项目.csv', '')
    strict = [r for r in rows if r['规则判定'] in ('局部修订', '重大修订') and r['规则来源级别'] == 'Y']
    tight = [r for r in strict if clean(r['工程量计算规则_OCR']).endswith('计算')
             and len(clean(r['工程量计算规则_OCR'])) >= 10]
    empty = sum(1 for r in rows if not clean(r['工程量计算规则_OCR']))
    us = sum(1 for r in rows if r['单位判定'] == '修订' and r['unit_src'] in ('strict', 'multi')
             and not (r['计量单位_OCR'] == 'm' and r['计量单位_2013基线'] in ('m2', 'm3')))
    books.append(dict(name=name, n=len(rows), us=us, rs=len(strict), tight=len(tight), empty=empty))

sec = []
sec.append('## 3. 收紧后的严格规则数（分册）\n')
sec.append('| 册 | 项目 | 规则列为空(合并单元格) | 单位修订 严格 | 规则修订 严格(v8) | **收紧后严格** |')
sec.append('|---|---|---|---|---|---|')
T = dict(n=0, us=0, rs=0, tight=0, empty=0)
for b in books:
    T['n'] += b['n']; T['us'] += b['us']; T['rs'] += b['rs']; T['tight'] += b['tight']; T['empty'] += b['empty']
    sec.append('| %s | %d | %d | %d | %d | **%d** |' % (b['name'][:14], b['n'], b['empty'], b['us'], b['rs'], b['tight']))
sec.append('| **合计** | **%d** | **%d** | **%d** | **%d** | **%d** |'
           % (T['n'], T['empty'], T['us'], T['rs'], T['tight']))
sec.append('')
sec.append('> 第四条件（「以『计算』收尾 + ≥10 字」）的依据：20 条专用样本里 9 条数据错误全部表现为断头/断尾/串列/水印，')
sec.append('> 其中 7 条抽取文本不是以「计算」收尾的完整句。收紧后 863 → **%d 条**。' % T['tight'])
sec.append('> 仍未解决：**%d 条（%.1f%%）条目规则列为空**——纵向合并单元格只把规则写在首行，其余行行窗内无块，只能标「待核实」。'
           % (T['empty'], 100.0 * T['empty'] / T['n']))
sec.append('')
sec.append('## 4. 结论（门禁）\n')
jud = list(csv.DictReader(open(os.path.join(OUT, '抽检_v8', '判决表.csv'), encoding='utf-8-sig')))
bk = collections.defaultdict(lambda: [0, 0])
for r in jud:
    if r['样本组'] != '门禁':
        continue
    if r['判决'] == '数据正确':
        bk[r['册']][0] += 1
    elif r['判决'] == '数据错误':
        bk[r['册']][1] += 1
n_rel = sum(1 for o, b2 in bk.items() if (b2[0] + b2[1]) and 100.0 * b2[1] / (b2[0] + b2[1]) <= 5.0)
sec.append('- 放行 **%d 册**（矿山：5 正确 / 0 错误 / 2 方法受限，样本仅 5 条）、降级 **%d 册**（数据错误率 28.6%%–83.3%%）。'
           % (n_rel, len(bk) - n_rel))
sec.append('- 降级主因不是抽检方法，而是**单位列与规则列的定位错误**（串行/切头/水印/上标丢失），逐条原页对照见第 1 节。')
sec.append('- 因此 `单位修订` / `规则修订` 两张表**不得作审定口径**；界面/报表须标「待核实」。2024 清单仍可用于**编码+名称**（4,175 条，命中索引 4,174）。')
sec.append('- 可升「候选」的部分：单位修订中 `unit_src=strict` 且非上标丢失的条目；规则修订中通过第四条件的 **%d 条**。两者都要抽检才能升「严格」。' % T['tight'])
sec.append('')
sec.append('## 5. 跨册差异定性（索引 4,207 行 vs 抽取 4,175 条）\n')
sec.append('| 类别 | 条数 | 性质 |')
sec.append('|---|---|---|')
sec.append('| 仅索引有 | 30 | 国标附录未单列（并入他项/仅措施）或 OCR 漏行，逐条见 `差异_九册_vs_索引_定性.csv` |')
sec.append('| 仅 OCR 有 | 1 | OCR 断字，非 2024 新增 |')
sec.append('| 索引重复编码 | 3 | 广联达索引同码两行（专业/版本并存）：031201003 / 031202003 / 031202004 |')
sec.append('')
sec.append('## 6. 对下游的影响（写给引擎）\n')
sec.append('1. 2024 清单**编码与名称**可用（4,174/4,175 命中）；**计量单位与计算规则不可用**，界面须显示「待核实」。')
sec.append('2. 若引擎已把 `std2024_item` 的 `unit_judge` / `rule_judge` 当审定值用，请回退为「候选」并加 `trust=B_待核实`。')
sec.append('3. 11-08 报告里的「规则修订严格 2,128」作废；引用请用 **v8 863 / 收紧后 %d**。' % T['tight'])
sec.append('')
sec.append('## 7. 复现命令\n')
sec.append('```powershell')
sec.append("$env:PYTHONUTF8='1'; $env:TEMP='D:\\dsh\\_tmp'; $env:TMP='D:\\dsh\\_tmp'")
sec.append(r"& 'D:\工作\audit\.venv\Scripts\python.exe' D:\dsh\计价软件\tools\82_books_v8.py")
sec.append(r"& 'D:\工作\audit\.venv\Scripts\python.exe' D:\dsh\计价软件\tools\83_gate_v8.py")
sec.append(r"& 'D:\工作\audit\.venv\Scripts\python.exe' D:\dsh\计价软件\tools\84_gate_v8_report.py")
sec.append(r"& 'D:\工作\audit\.venv\Scripts\python.exe' D:\dsh\计价软件\tools\85_report_final.py")
sec.append('```')
open(os.path.join(OUT, '判定汇总_最终.md'), 'w', encoding='utf-8').write(head + '\n' + '\n'.join(sec) + '\n')
print('合计：项目%d 规则空%d 单位严格%d 规则严格%d 收紧后%d' % (T['n'], T['empty'], T['us'], T['rs'], T['tight']))
