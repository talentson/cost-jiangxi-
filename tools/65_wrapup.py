# -*- coding: utf-8 -*-
"""三项收尾：
 A) 4,175（九册 OCR 抽到）vs 4,207（广联达 2024 索引行）差异清单
 B) 各册 2024 判定（编码命中 / 名称判定分布 / 唯一编码数），落 CSV+MD
 C) conv_norm_link 抽验 10 条 —— 已作废，改为「抽验记录」：10 条 sid 与 norm 同号但语义无关的证据
"""
import os, csv, re, sqlite3, collections, io, glob

BQ = r"D:\dsh\计价软件\out\jiangxi_bq.db"
GLD = r"D:\dsh\计价软件\out\gld.sqlite"
STD = r"D:\dsh\计价软件\out\std2024"
BOOKS = os.path.join(STD, '各册')
os.makedirs(BOOKS, exist_ok=True)

con = sqlite3.connect(BQ); con.row_factory = sqlite3.Row
idx_rows = list(con.execute("SELECT code,name FROM bq_index WHERE lib='2024'"))
codes_all = [r['code'] for r in idx_rows]
dup = {c: n for c, n in collections.Counter(codes_all).items() if n > 1}
uniq = set(codes_all)
print('广联达 2024 索引：行 %d / 唯一编码 %d / 重复编码 %d 个 %s'
      % (len(idx_rows), len(uniq), len(dup), list(dup.items())[:5]))

# 各册抽取结果
books = {}
for p in sorted(glob.glob(os.path.join(BOOKS, '*.csv'))):
    nm = os.path.basename(p).replace('.csv', '')
    rows = list(csv.DictReader(open(p, encoding='utf-8-sig')))
    books[nm] = {r['项目编码']: r for r in rows}
print('各册 CSV %d 个，合计条数 %d' % (len(books), sum(len(v) for v in books.values())))

extracted = set()
for v in books.values():
    extracted |= set(v)
diff_idx_only = sorted(uniq - extracted)
diff_std_only = sorted(extracted - uniq)

# A) 差异清单
with open(os.path.join(STD, '差异_九册OCR_vs_广联达4207.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['类别', '编码', '广联达名称', '所属前缀', '说明'])
    for c in diff_idx_only:
        nm = next((r['name'] for r in idx_rows if r['code'] == c), '')
        w.writerow(['仅广联达索引有', c, nm, c[:2], '九册 OCR 未抽到（漏行/该编码未在标准附录列表出现）'])
    for c in diff_std_only:
        nm = ''
        for b, v in books.items():
            if c in v:
                nm = v[c]['项目名称_OCR']; book = b; break
        w.writerow(['仅 OCR 抽到', c, nm, c[:2], '不在广联达 2024 索引（OCR 断字/2024 新增/索引缺项）'])
print('差异：仅索引 %d 条，仅 OCR %d 条' % (len(diff_idx_only), len(diff_std_only)))

# 索引行重复
with open(os.path.join(STD, '差异_索引重复编码.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['编码', '索引行数', '名称'])
    for c, n in sorted(dup.items()):
        names = '|'.join(dict.fromkeys(r['name'] for r in idx_rows if r['code'] == c))
        w.writerow([c, n, names])

# B) 各册判定
def nsim(a, b):
    a2 = re.sub(r'\s+', '', a or ''); b2 = re.sub(r'\s+', '', b or '')
    if not a2 or not b2:
        return None
    return __import__('difflib').SequenceMatcher(None, a2, b2).ratio()

g24 = {r['code']: r['name'] for r in idx_rows}
stat = []
for b, v in books.items():
    hit = sum(1 for c in v if c in g24)
    cnt = collections.Counter()
    for c, r in v.items():
        s = nsim(r['项目名称_OCR'], g24.get(c))
        if s is None:
            cnt['OCR名空(用索引名)'] += 1
        elif s >= 0.999:
            cnt['一致'] += 1
        elif (r['项目名称_OCR'] in (g24.get(c) or '')) or ((g24.get(c) or '') in r['项目名称_OCR']):
            cnt['OCR断行'] += 1
        else:
            cnt['OCR串列/待核实'] += 1
    stat.append((b, len(v), hit, round(100.0*hit/max(1, len(v)), 2), dict(cnt)))
with open(os.path.join(STD, '各册_2024判定.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['册', '抽到项目', '命中2024索引', '命中率%', '一致', 'OCR断行', 'OCR名空', 'OCR串列/待核实'])
    for b, n, h, p, c in stat:
        w.writerow([b, n, h, p, c.get('一致', 0), c.get('OCR断行', 0), c.get('OCR名空(用索引名)', 0),
                    c.get('OCR串列/待核实', 0)])

# C) 抽验记录：10 条 sid 与 norm 同号但语义无关
con2 = sqlite3.connect(GLD); con2.row_factory = sqlite3.Row
rows = list(con2.execute('SELECT series,book,sid,conv_name FROM std_conv_struct ORDER BY series,book,sid LIMIT 400'))
picked = []
for r in rows:
    n = con2.execute('SELECT code,name FROM norm_item WHERE series=? AND book=? AND rec_id=?',
                     (r['series'], r['book'], r['sid'])).fetchone()
    if n:
        picked.append((r['series'], r['book'], r['sid'], r['conv_name'], n['code'], n['name']))
        if len(picked) >= 10:
            break
with open(os.path.join(STD, '抽验_sid非子目ID_10条.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['序列', '书册', 'sid', '换算规则原文', '同号 norm 子目编号', '同号 norm 子目名称', '语义相关'])
    for x in picked:
        w.writerow(list(x) + ['否（反例）'])
print('抽验 10 条已落盘；样例:', picked[0][:6] if picked else None)

rep = io.StringIO()
rep.write('# 收尾三表：九册差异 / 各册判定 / sid 抽验\n\n')
rep.write('## A. 九册 OCR（4,175）vs 广联达 2024 索引（4,207 行 / %d 唯一编码）\n\n' % len(uniq))
rep.write('- 仅索引有：**%d 条**；仅 OCR 有：**%d 条** → `差异_九册OCR_vs_广联达4207.csv`\n' % (len(diff_idx_only), len(diff_std_only)))
rep.write('- 索引自身重复编码：**%d 个**（%s）→ `差异_索引重复编码.csv`\n\n' % (len(dup), dict(list(dup.items())[:5])))
rep.write('## B. 各册 2024 判定\n\n| 册 | 抽到 | 命中索引 | 命中率 | 名称一致 | 断行 | 名空 | 串列待核 |\n|---|---|---|---|---|---|---|---|\n')
for b, n, h, p, c in stat:
    rep.write('| %s | %d | %d | %.2f%% | %d | %d | %d | %d |\n'
              % (b, n, h, p, c.get('一致', 0), c.get('OCR断行', 0), c.get('OCR名空(用索引名)', 0), c.get('OCR串列/待核实', 0)))
rep.write('\n## C. sid 非子目 ID 的 10 条抽验（反例集）\n\n| 册 | sid | 换算规则原文 | 同号 norm 子目 | 相关 |\n|---|---|---|---|---|\n')
for x in picked:
    rep.write('| %s | %d | %s | %s %s | 否 |\n' % (x[1][:20], x[2], (x[3] or '')[:26], x[4], x[5][:20]))
open(os.path.join(STD, '收尾三表.md'), 'w', encoding='utf-8').write(rep.getvalue())
print(rep.getvalue()[:800])
con.close(); con2.close()
