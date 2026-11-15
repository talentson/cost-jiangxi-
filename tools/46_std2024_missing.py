# -*- coding: utf-8 -*-
"""补漏：找出广联达 2024 中 01 章（房建装饰）但国标 OCR 未抽到的编码，追加进报告与回图核对清单。"""
import sqlite3, csv, os, io

OUT = r"D:\dsh\计价软件\out\std2024"
con = sqlite3.connect(r"D:\dsh\计价软件\out\jiangxi_bq.db")
gld01 = {r[0]: r[1] for r in con.execute("SELECT code,name FROM bq_index WHERE lib='2024' AND code LIKE '01%'")}
std = {r[0] for r in con.execute("SELECT code FROM std2024_item")}
miss = sorted(set(gld01) - std)
extra = sorted(std - set(gld01))
print('广联达 01 章 %d 条；国标抽到 %d 条；漏抽 %d 条；国标多出 %d 条'
      % (len(gld01), len(std), len(miss), len(extra)))
for c in miss:
    print('  漏抽:', c, gld01[c])
for c in extra:
    print('  国标多:', c)

# 追加到回图核对清单
p = os.path.join(OUT, '回图核对清单.csv')
rows = list(csv.reader(open(p, encoding='utf-8-sig')))
hdr = rows[0]
exists = {r[0] for r in rows[1:]}
add = []
for c in miss:
    if c not in exists:
        add.append([c, gld01[c], '', '', 'OCR漏抽该编码（回图确认是否 OCR 丢行）'])
if add:
    with open(p, 'a', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f); w.writerows(add)
print('追加 %d 行到 回图核对清单.csv（现 %d 行）' % (len(add), len(rows) - 1 + len(add)))

# 追加报告小节
md = os.path.join(OUT, '对账_广联达索引4207.md')
t = open(md, encoding='utf-8').read()
block = io.StringIO()
block.write('\n## 7. 编码覆盖率精算（01 章 = 房建装饰）\n\n')
block.write('| 项 | 数 |\n|---|---|\n')
block.write('| 广联达 2024 索引 01 章编码 | %d |\n' % len(gld01))
block.write('| 国标 OCR 抽到 | %d |\n' % len(std))
block.write('| 覆盖率 | **%.1f%%** |\n' % (100.0 * len(std) / len(gld01)))
block.write('| OCR 漏抽 | %d（见下，已并入回图核对清单） |\n' % len(miss))
block.write('| 国标多出（索引无） | %d |\n\n' % len(extra))
for c in miss:
    block.write('- 漏抽 `%s` %s\n' % (c, gld01[c]))
block.write('\n> 广联达 2024 索引全库 %d 条（03 安装 1192、08 市政?744、04 598、02 529、01 472…），'
            '本册只覆盖 01 房建装饰，其余专业等后续 OCR 册。\n' % 4207)
if '## 7. 编码覆盖率精算' not in t:
    t = t.rstrip() + '\n' + block.getvalue()
    open(md, 'w', encoding='utf-8').write(t)
    print('已追加报告小节')
con.close()
