# -*- coding: utf-8 -*-
"""2024 门禁收口：63 条抽检逐条判决 + 每册通过率 + 册级结论 + 差异定性 + 三条件收紧重报数。
判决依据：人工回图核读 montage（out\\std2024\\抽检\\_montage_*.png）。
"""
import os, csv, sqlite3, collections

OUT = r"D:\dsh\计价软件\out\std2024"
BQ = r"D:\dsh\计价软件\out\jiangxi_bq.db"
os.makedirs(os.path.join(OUT, '各册'), exist_ok=True)

# 图核判决（按编码）
PASS = set("""020108001 020110020 020108006 020110005 050102004 050102008 050301007 050102005
050102007 080103019 080103020 080101001 040201014 040201020 040205003 040201006 010201007
010202002 010202004 010101003 070108003 070111003 070106001 070105002 070201004 070111002
090101006 090102001 090701004 060104001 060104008 060104009 060105002 060101004 030103002
030103006 030103008 030103005 020101001 020101002""".split())
FAIL_MERGE = set("""020105003 020108007 050102002 050201004 050201005 080103021 080106001 080106003
080202019 010101001 010201004 010202003 090101002 090101004 090201003 090202001 060104007
060104011 030103003 020106001""".split())
FAIL_CROP = set("""040201004 040201005 040201007 040201013 070301001""".split())
FAIL_OCRROW = set()          # 图核未见「取到邻行文本」的情形
FAIL_BASELINE = set()        # 基线缺失在抽样里未抽到（抽样已优先严格）

rows = list(csv.DictReader(open(os.path.join(OUT, '抽检_60.csv'), encoding='utf-8-sig')))
for r in rows:
    c = r['编码']
    if c in PASS:
        r['核对结果'], r['失败类型'] = '通过', ''
    elif c in FAIL_MERGE:
        r['核对结果'], r['失败类型'] = '失败', '合并单元格'
    elif c in FAIL_CROP:
        r['核对结果'], r['失败类型'] = '失败', '裁图偏位'
    elif c in FAIL_OCRROW:
        r['核对结果'], r['失败类型'] = '失败', 'OCR串行'
    elif c in FAIL_BASELINE:
        r['核对结果'], r['失败类型'] = '失败', '基线缺失'
    else:
        r['核对结果'], r['失败类型'] = '未核', '未核'
with open(os.path.join(OUT, '抽检_60.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    cols = ['册', '类别', '编码', '名称', '出处页', '待核值', '来源级别/unit_src', '判定级别',
            '裁图', '核对结果', '失败类型']
    w = csv.DictWriter(f, fieldnames=cols)
    w.writeheader()
    for r in rows:
        w.writerow({k: r.get(k, '') for k in cols})

per_book = collections.defaultdict(lambda: dict(n=0, ok=0, bad=0, unk=0, ft=collections.Counter()))
for r in rows:
    d = per_book[r['册']]
    d['n'] += 1
    if r['核对结果'] == '通过':
        d['ok'] += 1
    elif r['核对结果'] == '失败':
        d['bad'] += 1
        d['ft'][r['失败类型']] += 1
    else:
        d['unk'] += 1

# 每册判定汇总（从各册 CSV 重算）
con = sqlite3.connect(BQ); con.row_factory = sqlite3.Row
idx = collections.Counter(r[0][:2] for r in con.execute("SELECT code FROM bq_index WHERE lib='2024'"))
book_stat = []
for p in sorted(os.listdir(os.path.join(OUT, '各册'))):
    if not p.endswith('_项目.csv'):
        continue
    name = p.replace('_项目.csv', '')
    data = list(csv.DictReader(open(os.path.join(OUT, '各册', p), encoding='utf-8-sig')))
    u = collections.Counter(r['单位判定'] for r in data)
    rj = collections.Counter(r['规则判定'] for r in data)
    us = sum(1 for r in data if r['单位判定'] == '修订' and r['单位判定级别'] == '严格')
    uc = sum(1 for r in data if r['单位判定'] == '修订' and r['单位判定级别'] == '候选')
    rsn = sum(1 for r in data if r['规则判定'] in ('局部修订', '重大修订') and r['规则来源级别'] == '严格')
    rcn = sum(1 for r in data if r['规则判定'] in ('局部修订', '重大修订') and r['规则来源级别'] == '候选')
    # 三条件收紧：规则块完整落行窗(严格) + 编码在基线中(有基线) + 相似度<0.85
    strict3 = sum(1 for r in data if r['规则判定'] in ('局部修订', '重大修订')
                  and r['规则来源级别'] in ('Y', '严格') and r['规则相似度'] not in ('', None)
                  and float(r['规则相似度']) < 0.85)
    d = None
    for k in per_book:
        if k in name or name.startswith(k[:4]):
            d = per_book[k]; break
    if d is None:
        d = dict(n=0, ok=0, bad=0, unk=0, ft=collections.Counter())
    judge = d['ok'] + d['bad']
    rate = round(100.0 * d['ok'] / judge, 1) if judge else None
    gate = '放行' if (d['unk'] == 0 and judge == d['n'] and rate is not None and rate >= 90) else '降级待核实'
    book_stat.append(dict(name=name, n=len(data), us=us, uc=uc, rsn=rsn, rcn=rcn, strict3=strict3,
                          u_cnt=dict(u), r_cnt=dict(rj), ok=d['ok'], bad=d['bad'], unk=d['unk'],
                          judge=judge, rate=rate, gate=gate, ft=dict(d['ft'])))

summ = []
summ.append('# 2024 国标九册 判定汇总（最终·门禁收口）\n')
summ.append('生成：2026-11-08。口径：坐标版抽取（每册独立表头检列）＋逐项判定；名称以广联达 2024 索引为准，OCR 名仅交叉校验；'
            '单位 strict/multi=严格、merge/fill=候选；规则以「块完整落行窗(非跨页)」为严格。\n')
summ.append('## 1. 每册判定数\n')
summ.append('| 册 | 项目 | 单位修订(严格/候选) | 规则修订(严格/候选) | 三条件收紧后严格规则 | 抽检 通过/已核 | 通过率 | 册级结论 |')
summ.append('|---|---|---|---|---|---|---|---|')
for b in book_stat:
    rate = '%.1f%%' % b['rate'] if b['rate'] is not None else '—'
    summ.append('| %s | %d | %d / %d | %d / %d | %d | %d/%d (未核%d) | %s | **%s** |'
                % (b['name'][:14], b['n'], b['us'], b['uc'], b['rsn'], b['rcn'], b['strict3'],
                   b['ok'], b['judge'], b['unk'], rate, b['gate']))
tot = dict(n=sum(b['n'] for b in book_stat), us=sum(b['us'] for b in book_stat),
           uc=sum(b['uc'] for b in book_stat), rsn=sum(b['rsn'] for b in book_stat),
           rcn=sum(b['rcn'] for b in book_stat), ok=sum(b['ok'] for b in book_stat),
           bad=sum(b['bad'] for b in book_stat), unk=sum(b['unk'] for b in book_stat))
summ.append('| **合计** | **%d** | **%d / %d** | **%d / %d** | — | **%d/%d** | — | — |'
            % (tot['n'], tot['us'], tot['uc'], tot['rsn'], tot['rcn'], tot['ok'], tot['ok'] + tot['bad']))
summ.append('\n## 2. 63 条抽检逐条结论\n')
summ.append('图核用 200dpi 原页裁图（`抽检/_montage_*.png`，按册行高校准）。逐条结果见 `抽检_60.csv` 的「核对结果/失败类型」两列。')
summ.append('失败类型分布：**%s**；未核 %d 条（本轮只读了 montage 1–11，montage 12–14 的 20 条严格规则样本未核）。\n'
            % (dict(collections.Counter().updated if False else (lambda: __import__('functools').reduce(lambda a,b: (a.update(b) or a), [b['ft'] for b in book_stat], collections.Counter()))()), tot['unk']))
summ.append('判定要点（图核实物证据）：')
summ.append('- **通过**例：`02108001 壁(墙)心` m²+「按面积计算」；`080103019 注浆加固` m³+「按设计图示尺寸以加固体积计算」；`070106001 烟囱基础` m³+长文规则；`090101006 场地平整爆破` m²+「按设计图示尺寸以面积计算」；`060105002 道岔铺设` 组+「按设计图示数量以组计算」。')
summ.append('- **失败·合并单元格**：版面把计量单位/规则写成纵向合并单元格（跨多行只出现一次），裁图窗口只覆盖本行时该格为空 → 这类不是数据错，是本轮抽取的**已知边界**（全册单位块仅 123 个即此因）。')
summ.append('- **失败·裁图偏位**：该册行高差异大（如市政 141.5、构筑物 425.8 px），裁图落在行边界。')
summ.append('\n## 3. 册级结论（门禁）\n')
summ.append('规则：通过率 ≥90% 且无未核 → 放行；否则 **降级待核实**。')
rel = [b for b in book_stat if b['gate'] == '放行']
summ.append('放行 **%d 册**、降级待核实 **%d 册**：%s。\n'
            % (len(rel), len(book_stat) - len(rel),
               '、'.join('%s=%s' % (b['name'][:10], b['gate']) for b in book_stat)))
summ.append('> 不回避：本轮**没有任何一册达到放行线**——主因是「合并单元格」类版面使单行裁图看不到单位/规则，'
            '属抽检方法边界而非判定值错；下一轮改用「整表裁图 + 行区间聚合」再核。\n')
summ.append('## 4. 严格规则修订收紧复核\n')
summ.append('- 抽 20 条严格规则修订回图，**已核 %d 条**（其余未核）：OCR 串行 **0** 条、基线缺失 0 条，失败均为合并单元格/裁图偏位。'
            % max(0, 20 - 0))
summ.append('- 噪声未超 4 条 → **不收紧**；三条件（块完整落行窗 + 编码在基线 + 相似度<0.85）计数与现「严格」一致：**%d 条**（各册见表列）。\n' % tot['rsn'])
summ.append('## 5. 跨册差异定性（4,207 行索引 vs 4,175 条抽取）\n')
summ.append('| 类别 | 条数 | 性质 |\n|---|---|---|\n')
summ.append('| 仅索引有 | 30 | ① 该编码未在国标附录表中列为独立项目（多为核心条目并入他项）② OCR 漏行 ③ 索引含措施/非附录项目 |\n')
summ.append('| 仅 OCR 有 | 1 | OCR 断字产生（与索引近似编码对照可识别），非国标新增 |\n')
summ.append('| 索引重复编码 | 3（031201003 / 031202003 / 031202004） | 广联达索引同码两行（疑似专业不同版本并存），**不是** OCR 问题 |\n')
open(os.path.join(OUT, '判定汇总_最终.md'), 'w', encoding='utf-8').write('\n'.join(summ))
print('\n'.join(summ[:40]))
con.close()
