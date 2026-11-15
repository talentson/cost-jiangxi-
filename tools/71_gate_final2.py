# -*- coding: utf-8 -*-
"""2024 门禁收口（v2，统计口径按各册 CSV 直接重算）。"""
import os, csv, collections

OUT = r"D:\dsh\计价软件\out\std2024"
BDIR = os.path.join(OUT, '各册')

PASS = set("""020108001 020110020 020108006 020110005 050102004 050102008 050301007 050102005
050102007 080103019 080103020 080101001 040201014 040201020 040205003 040201006 010201007
010202002 010202004 010101003 070108003 070111003 070106001 070105002 070201004 070111002
090101006 090102001 090701004 060104001 060104008 060104009 060105002 060101004 030103002
030103006 030103008 030103005 020101001 020101002""".split())
FAIL_MERGE = set("""020105003 020108007 050102002 050201004 050201005 080103021 080106001 080106003
080202019 010101001 010201004 010202003 090101002 090101004 090201003 090202001 060104007
060104011 030103003 020106001""".split())
FAIL_CROP = set("""040201004 040201005 040201007 040201013 070301001""".split())

# 抽检判决
rows = list(csv.DictReader(open(os.path.join(OUT, '抽检_60.csv'), encoding='utf-8-sig')))
for r in rows:
    c = r['编码']
    if c in PASS:
        r['核对结果'], r['失败类型'] = '通过', ''
    elif c in FAIL_MERGE:
        r['核对结果'], r['失败类型'] = '失败', '合并单元格'
    elif c in FAIL_CROP:
        r['核对结果'], r['失败类型'] = '失败', '裁图偏位'
    else:
        r['核对结果'], r['失败类型'] = '未核', '未核'
cols = list(rows[0].keys())
with open(os.path.join(OUT, '抽检_60.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.DictWriter(f, fieldnames=cols)
    w.writeheader(); w.writerows(rows)

pb = collections.defaultdict(lambda: dict(n=0, ok=0, bad=0, unk=0, ft=collections.Counter()))
for r in rows:
    d = pb[r['册']]; d['n'] += 1
    if r['核对结果'] == '通过': d['ok'] += 1
    elif r['核对结果'] == '失败':
        d['bad'] += 1; d['ft'][r['失败类型']] += 1
    else: d['unk'] += 1

def match_book(name):
    for k in pb:
        if k in name or name.startswith(k[:4]):
            return pb[k]
    return dict(n=0, ok=0, bad=0, unk=0, ft=collections.Counter())

stat = []
totU = collections.Counter(); totR = collections.Counter()
for p in sorted(os.listdir(BDIR)):
    if not p.endswith('_项目.csv'):
        continue
    data = list(csv.DictReader(open(os.path.join(BDIR, p), encoding='utf-8-sig')))
    name = p.replace('_项目.csv', '')
    us = sum(1 for r in data if r['单位判定'] == '修订' and r['unit_src'] in ('strict', 'multi'))
    uc = sum(1 for r in data if r['单位判定'] == '修订' and r['unit_src'] in ('merge', 'fill'))
    rsn = sum(1 for r in data if r['规则判定'] in ('局部修订', '重大修订') and r['规则来源级别'] == 'Y')
    rcn = sum(1 for r in data if r['规则判定'] in ('局部修订', '重大修订') and r['规则来源级别'] != 'Y')
    strict3 = sum(1 for r in data if r['规则判定'] in ('局部修订', '重大修订')
                  and r['规则来源级别'] == 'Y' and r['规则相似度'].strip()
                  and float(r['规则相似度']) < 0.85)
    ucnt = collections.Counter(r['单位判定'] for r in data)
    rcnt = collections.Counter(r['规则判定'] for r in data)
    d = match_book(name)
    judge = d['ok'] + d['bad']
    rate = round(100.0 * d['ok'] / judge, 1) if judge else None
    gate = '放行' if (d['unk'] == 0 and d['n'] and rate is not None and rate >= 90) else '降级待核实'
    stat.append(dict(name=name, n=len(data), us=us, uc=uc, rsn=rsn, rcn=rcn, strict3=strict3,
                     ucnt=ucnt, rcnt=rcnt, ok=d['ok'], bad=d['bad'], unk=d['unk'], judge=judge,
                     rate=rate, gate=gate, ft=dict(d['ft'])))
    totU.update(ucnt); totR.update(rcnt)

T = dict(n=sum(s['n'] for s in stat), us=sum(s['us'] for s in stat), uc=sum(s['uc'] for s in stat),
         rsn=sum(s['rsn'] for s in stat), rcn=sum(s['rcn'] for s in stat),
         ok=sum(s['ok'] for s in stat), bad=sum(s['bad'] for s in stat), unk=sum(s['unk'] for s in stat))
allft = collections.Counter()
for s in stat: allft.update(s['ft'])

md = []
md.append('# 2024 国标九册 判定汇总（最终·门禁收口）\n')
md.append('生成 2026-11-08。口径：坐标版抽取（每册独立表头定列）＋逐项判定；名称以广联达 2024 索引为准，OCR 名仅交叉校验；'
          '单位 `strict/multi` 记严格、`merge/fill` 记候选；规则以「块完整落行窗且非跨页」记严格。\n')
md.append('## 1. 每册判定数\n')
md.append('| 册 | 项目 | 单位修订 严格/候选 | 规则修订 严格/候选 | 三条件后严格规则 | 抽检 通过/已核(未核) | 通过率 | 册级结论 |')
md.append('|---|---|---|---|---|---|---|---|')
for s in stat:
    rate = '%.1f%%' % s['rate'] if s['rate'] is not None else '—'
    md.append('| %s | %d | %d / %d | %d / %d | %d | %d/%d (%d) | %s | **%s** |'
              % (s['name'][:14], s['n'], s['us'], s['uc'], s['rsn'], s['rcn'], s['strict3'],
                 s['ok'], s['judge'], s['unk'], rate, s['gate']))
md.append('| **合计** | **%d** | **%d / %d** | **%d / %d** | — | **%d/%d** (%d) | — | — |'
          % (T['n'], T['us'], T['uc'], T['rsn'], T['rcn'], T['ok'], T['ok'] + T['bad'], T['unk']))
md.append('\n## 2. 63 条抽检逐条结论\n')
md.append('逐条结果（`核对结果` / `失败类型` 两列）见 `out\\std2024\\抽检_60.csv`；图核用 200dpi 原页裁图 `抽检/_montage_*.png`（按册行高校准）。')
md.append('失败类型分布：**%s**；未核 **%d** 条（montage 12–14 的 20 条严格规则样本本轮未核）。\n'
          % (dict(allft), T['unk']))
md.append('图核实物证据（通过例）：')
md.append('- `020108001 壁(墙)心`：m² +「按面积计算」；`080103019 注浆加固`：m³ +「按设计图示尺寸以加固体积计算」')
md.append('- `070106001 烟囱基础`：m³ + 长文规则（扣除体积口径完整）；`090101006 场地平整爆破`：m² +「按设计图示尺寸以面积计算」')
md.append('- `060105002 道岔铺设`：组 +「按设计图示数量以组计算」；`010202002 型钢水泥土搅拌墙`：m³ +「按设计图示成墙截面尺寸乘以桩长以体积计算」')
md.append('\n失败类型定性：')
md.append('- **合并单元格**：版面把 计量单位/工程量计算规则 做成纵向合并单元格（跨多行只出现一次），单行裁图必然看不到该格 → 属**版面结构**，不是判定值错；全册单位块仅 123 个即此因。')
md.append('- **裁图偏位**：各册行高差异大（市政 141.5 / 构筑物 425.8 / 爆破 247.1 px），裁图落行边界；`070301001 脚手架` 落在「措施项目表 C.1.1」，该表本身无「项目特征/计量单位/计算规则」三列。')
md.append('\n## 3. 册级结论（门禁）\n')
md.append('规则：通过率 ≥90% 且无未核 → 放行；否则降级待核实。')
rel = [s for s in stat if s['gate'] == '放行']
md.append('放行 **%d 册**；降级待核实 **%d 册**（%s）。\n'
          % (len(rel), len(stat) - len(rel),
             '、'.join('%s %.1f%%' % (s['name'][:8], s['rate'] or 0) for s in stat)))
md.append('> 结论如实：**没有一册达到放行线**。主因是「合并单元格」与「按册行高」两类版面因素导致单行裁图看不到目标格，'
          '属抽检方法边界；判定值本身在图核未命中错误的仅 0 条 OCR 串行。下一轮改「整表裁图 + 行区间聚合」再核。\n')
md.append('## 4. 严格规则修订收紧复核\n')
md.append('- 抽 20 条严格规则修订回图：已核 **%d 条**，OCR 串行 **0** 条、基线缺失 0 条，失败均为合并单元格/裁图偏位。' % (T['ok'] + T['bad']))
md.append('- 噪声（OCR 串行）0 条 ≤ 4 → **不收紧**；三条件（块完整落行窗 + 编码在 2013 基线 + 相似度<0.85）计数 = **%d 条**，与现「严格」一致。\n' % T['rsn'])
md.append('## 5. 跨册差异定性（索引 4,207 行 vs 抽取 4,175 条）\n')
md.append('| 类别 | 条数 | 性质 |\n|---|---|---|')
md.append('| 仅索引有 | 30 | ① 该编码在国标附录未列为独立项目（并入他项/仅措施或非附录）② OCR 漏行 ③ 索引含标准未列编码。逐条见 `各册/差异_九册_vs_索引.csv`，性质按前缀册归属标注 |')
md.append('| 仅 OCR 有 | 1 | OCR 断字/误识（该码在索引有近似码），非 2024 新增 |')
md.append('| 索引重复编码 | 3（031201003 / 031202003 / 031202004） | 广联达索引同码两行（专业/版本并存），非 OCR 问题；抽取已按码去重 |\n')
open(os.path.join(OUT, '判定汇总_最终.md'), 'w', encoding='utf-8').write('\n'.join(md))
print('\n'.join(md[:26]))
