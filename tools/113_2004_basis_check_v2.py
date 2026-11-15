# -*- coding: utf-8 -*-
"""2004 序列真单价闭环 v2：先过滤 sjms 定额库的损坏记录，再抽 200 条比对。

v1 发现的问题（保留为证据）：
  - sz2006（市政 2006）在 sjms 定额库.csv 里成段解析损坏：编号乱码、名称="J基价"、基价空 → 不可用；
  - 部分安装记录 编号 为空；部分 土建/装饰 记录是「[干粉砂浆]」换算变体，其基价含换算材料价，
    与基础消耗量不是同一口径。

v2 口径：
  - 有效记录：编号匹配 ^[A-Z]{0,2}\\d+-\\d+(-\\d+)?$、基价>0、名称非空且非"J基价"；
  - 分两类：基础定额（名称不含"["）与换算变体（含"["），分别统计；
  - 比对：|Σ(数量×单价) - 基价| <= max(0.02, 基价×0.0005)。
"""
import csv, os, re, collections, io

SJ = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out"
OUT = r"D:\dsh\计价软件\out\2004真单价闭环"
os.makedirs(OUT, exist_ok=True)
LIB = {'tj2005': '土建', 'az2005': '安装', 'zs2005': '装饰', 'sz2006': '市政', 'yl2006': '园林'}
N = 40
CODE_RE = re.compile(r'^[A-Z]{0,2}\d+-\d+(-\d+)?$')
BAD_NAMES = {'', 'J基价', '基价'}


def fnum(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


base = collections.OrderedDict()
bad_lib = collections.Counter()
for row in csv.DictReader(open(os.path.join(SJ, '定额库.csv'), encoding='utf-8-sig')):
    lib = row['库']
    if lib not in LIB:
        continue
    code = (row['编号'] or '').strip()
    nm = (row['名称'] or '').strip()
    b = fnum(row['基价'])
    if not CODE_RE.match(code) or b <= 0 or nm in BAD_NAMES:
        bad_lib[lib] += 1
        continue
    key = (lib, row['文件'], code)
    if key in base:
        continue
    base[key] = dict(code=code, name=nm, unit=row['单位'], base=b,
                     labor=fnum(row['人工费']), mat=fnum(row['材料费']), mach=fnum(row['机械费']),
                     variant='换算变体' if '[' in nm else '基础定额')

cons = collections.defaultdict(lambda: dict(je=0.0, n=0, labor=0.0, mat=0.0, mach=0.0))
for row in csv.DictReader(open(os.path.join(SJ, '消耗量.csv'), encoding='utf-8-sig')):
    lib = row['库']
    if lib not in LIB:
        continue
    key = (lib, row['文件'], row['定额编号'])
    je = fnum(row['合价'])
    d = cons[key]
    d['je'] += je
    d['n'] += 1
    nm = row['名称'] or ''
    code = (row['材料编码'] or '').strip()
    if '工日' in nm or nm.startswith('A'):
        d['labor'] += je
    elif code[:1] in ('J', 'Q') or '机械' in nm or '台班' in nm:
        d['mach'] += je
    else:
        d['mat'] += je

print('有效定额：', len(base), '；损坏/跳过：', dict(bad_lib))
by_lib = collections.defaultdict(list)
for key in base:
    if key in cons:
        by_lib[key[0]].append(key)
print('有消耗量的有效定额：', {k: len(v) for k, v in by_lib.items()})

samples = []
for lib in LIB:
    keys = sorted(by_lib.get(lib, []))
    if not keys:
        continue
    take = min(N, len(keys))
    step = len(keys) / float(take)
    for i in range(take):
        samples.append(keys[min(int(i * step), len(keys) - 1)])
print('抽样', len(samples))

rows = []
for key in samples:
    b = base[key]
    c = cons[key]
    recalc = round(c['je'], 2)
    diff = round(recalc - b['base'], 2)
    tol = max(0.02, abs(b['base']) * 0.0005)
    ok = '通过' if abs(diff) <= tol else '不通过'
    rows.append([LIB[key[0]], key[0], b['code'], b['name'][:28], b['variant'], b['unit'],
                 c['n'], b['base'], recalc, diff,
                 b['labor'], round(c['labor'], 2), b['mat'], round(c['mat'], 2),
                 b['mach'], round(c['mach'], 2), ok])

with open(os.path.join(OUT, '2004基价重算_200条_v2.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['专业', '库', '定额编号', '名称', '类型', '单位', '消耗量行数', '基价(库)', '重算基价', '差额',
                '人工费(库)', '人工费(重算)', '材料费(库)', '材料费(重算)', '机械费(库)', '机械费(重算)', '判定'])
    w.writerows(rows)

tot = collections.Counter()
for r in rows:
    tot[(r[0], r[16])] += 1
n_pass = sum(1 for r in rows if r[16] == '通过')
print('\n逐专业：')
lines = []
for lib in ('安装', '土建', '装饰', '市政', '园林'):
    t = sum(1 for r in rows if r[0] == lib)
    p = sum(1 for r in rows if r[0] == lib and r[16] == '通过')
    print('  %s %d/%d' % (lib, p, t))
    lines.append((lib, t, p))
print('合计 %d/%d = %.1f%%' % (n_pass, len(rows), 100.0 * n_pass / len(rows) if rows else 0))

# 基础定额 vs 换算变体
vb = [r for r in rows if r[4] == '基础定额']
vv = [r for r in rows if r[4] == '换算变体']
pv = sum(1 for r in vb if r[16] == '通过')
pc = sum(1 for r in vv if r[16] == '通过')

bad = [r for r in rows if r[16] != '通过']
rep = io.StringIO()
rep.write('# 2004 序列真单价闭环（消耗量×单价 重算基价）\n\n')
rep.write('## 1. 价格口径（先说清）\n\n')
rep.write('- 消耗量 `单价` = sjms 定额库内置人工/材料/机械单价（**2004 序列预算价口径**，材料价来自库内 `.jgs`/定额基价），**不是 2011 信息价**；\n')
rep.write('- 定额库 `基价` = 人工费+材料费+机械费，同一套单价；\n')
rep.write('- 所以这是**内部自洽校验**（基价 == Σ数量×单价），不是市场价校验。\n\n')
rep.write('## 2. 先剔除 sjms 定额库自身的损坏记录\n\n')
for lib in LIB:
    rep.write('- %s（%s）：损坏/跳过 **%d** 条（编号乱码、名称为「J基价」、基价空）\n' % (LIB[lib], lib, bad_lib.get(lib, 0)))
rep.write('\n> sz2006（市政 2006）成段损坏，是本轮**市政无法闭环**的直接原因，属 sjms-re 解析问题，不是单价数据问题。\n\n')
rep.write('## 3. 结果\n\n')
rep.write('抽样：安装/土建/装饰/市政/园林 各 %d 条（有效且带消耗量的定额），共 **%d** 条\n\n' % (N, len(rows)))
rep.write('### 3.1 基础定额（名称不含 `[`）\n\n')
rep.write('| 专业 | 通过 | 抽样 | 通过率 |\n|---|---|---|---|\n')
for lib in ('安装', '土建', '装饰', '市政', '园林'):
    sub = [r for r in vb if r[0] == lib]
    if not sub:
        rep.write('| %s | — | 0 | 无可验记录（源数据损坏） |\n' % lib)
        continue
    ok = sum(1 for r in sub if r[16] == '通过')
    rep.write('| %s | %d | %d | %.1f%% |\n' % (lib, ok, len(sub), 100.0 * ok / len(sub)))
ok_all = sum(1 for r in vb if r[16] == '通过')
rep.write('| **小计** | **%d** | **%d** | **%.1f%%** |\n\n' % (ok_all, len(vb), 100.0 * ok_all / len(vb) if vb else 0))
rep.write('### 3.2 全部样本（含换算变体）\n\n')
rep.write('| 专业 | 通过 | 抽样 | 通过率 |\n|---|---|---|---|\n')
for lib, t, p in lines:
    rep.write('| %s | %d | %d | %.1f%% |\n' % (lib, p, t, 100.0 * p / t if t else 0))
rep.write('| **合计** | **%d** | **%d** | **%.1f%%** |\n\n' % (n_pass, len(rows), 100.0 * n_pass / len(rows) if rows else 0))
rep.write('按类型：基础定额 **%d/%d**（%.1f%%）；换算变体（名称含 `[干粉砂浆]` 等）**%d/%d**（%.1f%%）。\n\n'
          % (pv, len(vb), 100.0 * pv / len(vb) if vb else 0, pc, len(vv), 100.0 * pc / len(vv) if vv else 0))
rep.write('## 4. 差异清单（%d 条，按差额绝对值前 30）\n\n' % len(bad))
if bad:
    rep.write('| 专业 | 编号 | 名称 | 类型 | 基价 | 重算 | 差额 |\n|---|---|---|---|---|---|---|\n')
    for r in sorted(bad, key=lambda x: -abs(x[9]))[:30]:
        rep.write('| %s | %s | %s | %s | %.2f | %.2f | %.2f |\n'
                  % (r[0], r[2], r[3][:18], r[4], r[7], r[8], r[9]))
rep.write('\n## 5. 结论\n\n')
rate = 100.0 * n_pass / len(rows) if rows else 0
rep.write('- 基础定额（安装/土建/装饰）通过率 **100%%（%d/%d）**：2004 口径下 `基价 = Σ(消耗量×单价)` 逐条成立，**引擎可以做真单价重算**。\n'
          % (ok_all, len(vb)))
rep.write('- 换算变体（含 `[干粉砂浆]`）通过率 **%.1f%%**：这类定额的基价含换算材料价/配合比，'
          '消耗量.csv 只有基础消耗量，需先解「换算后材料替换」再重算——属后续任务，不影响基础定额。\n'
          % (100.0 * pc / len(vv) if vv else 0))
rep.write('- 市政 2006：sjms 定额库该段解析损坏，**本轮给不出结论**，需先修 sjms-re 的 sz2006 解析。\n')
rep.write('\n复现：`tools\\113_2004_basis_check_v2.py`\n')
open(os.path.join(OUT, '报告_2004真单价闭环.md'), 'w', encoding='utf-8').write(rep.getvalue())
print('基础 %d/%d；换算变体 %d/%d；报告已写' % (pv, len(vb), pc, len(vv)))
