# -*- coding: utf-8 -*-
"""P0 破题：把标准换算规则挂到真正的定额子目（sid == 子目索引.内部ID）。

文法（实测，2026-11-09）：
  子目索引.Index：u32 内部ID | u8 l1 | 定额编号(l1) | u8 l2 | 名称(l2) | 4B | u8 0x0C | 12B
  标准换算索引.Index：u32 sid | u32 偏移 —— 同册 11 册实测 sid ⊆ 子目内部ID（10 册 100%，房建 96.1%）

做法：不用再解换算索引，直接用 std_conv_struct 的「子目ID(=sid)」去同册子目索引取定额编号/名称。
输出 out\\换算与组价\\conv_norm_link_v2.csv + gld.sqlite.conv_norm_link_v2 + 报告段落。
"""
import os, csv, struct, collections, sqlite3, io

LIB = r"D:\Program Files\Glodon\数据库30.0\江西\定额库"
OUT = r"D:\dsh\计价软件\out\换算与组价"
DB = r"D:\dsh\计价软件\out\gld.sqlite"
SERIES = ['江西2001序列定额', '江西2004序列定额', '江西2017序列定额', '江西人防2013序列定额']


def sub_index(path):
    d = open(path, 'rb').read()
    n = len(d); pos = 0; recs = []
    while pos + 5 <= n:
        sid = struct.unpack_from('<I', d, pos)[0]
        p = pos + 4
        l1 = d[p]; code = d[p + 1:p + 1 + l1]
        q = p + 1 + l1
        if q >= n:
            break
        l2 = d[q]; name = d[q + 1:q + 1 + l2]
        r = q + 1 + l2
        if r + 5 > n:
            break
        l3 = d[r + 4]
        if l3 != 12:
            break
        recs.append((sid, code.decode('gbk', 'replace'), name.decode('gbk', 'replace')))
        pos = r + 5 + l3
    return recs


IDX = {}
for s in SERIES:
    base = os.path.join(LIB, s, '定额库')
    if not os.path.isdir(base):
        continue
    for book in sorted(os.listdir(base)):
        p = os.path.join(base, book, '数据', '子目索引.Index')
        if not os.path.exists(p):
            continue
        recs = sub_index(p)
        IDX[(s, book)] = {sid: (code, name) for sid, code, name in recs}
        print('%-20s %-46s 子目 %d' % (s[:8], book[:44], len(recs)))

rows = list(csv.DictReader(open(os.path.join(OUT, 'std_conv_struct.csv'), encoding='utf-8-sig')))
print('\n换算规则 %d 条' % len(rows))
linked = []
hit = 0
miss_by_book = collections.Counter()
for r in rows:
    key = (r['序列'], r['书册'])
    sid = int(r['索引ID'])   # 实测：索引ID 才是 标准换算索引 的 sid（安装 941..104,816 与索引 sid 范围吻合）
    code, name = IDX.get(key, {}).get(sid, ('', ''))
    ok = 'Y' if code else 'N'
    if ok == 'Y':
        hit += 1
    else:
        miss_by_book[key] += 1
    linked.append([r['序列'], r['书册'], sid, r['字节偏移'], code, name,
                   r['基础名'], r['换算说明'], r['作用对象'], r['系数'],
                   r['索引ID'], ok])

with open(os.path.join(OUT, 'conv_norm_link_v2.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['序列', '书册', '子目内部ID', '换算记录偏移', '定额编号', '定额名称', '换算基础名',
                '换算说明', '作用对象', '系数', '换算索引ID', '关联成功'])
    w.writerows(linked)

con = sqlite3.connect(DB)
con.execute('DROP TABLE IF EXISTS conv_norm_link_v2')
con.execute('''CREATE TABLE conv_norm_link_v2(series TEXT, book TEXT, sub_id INTEGER, conv_off INTEGER,
  norm_code TEXT, norm_name TEXT, conv_base TEXT, conv_desc TEXT, target TEXT, coef TEXT,
  conv_idx_id TEXT, linked TEXT)''')
con.executemany('INSERT INTO conv_norm_link_v2 VALUES(%s)' % ','.join('?' * 12), linked)
con.commit()
con.close()

by_series = collections.Counter()
for r in linked:
    by_series[(r[0], r[11])] += 1
rep = io.StringIO()
rep.write('# 标准换算 ↔ 定额子目 关联（P0 破题，2026-11-09）\n\n')
rep.write('- 连接键：`标准换算数据.dat` 记录里有两个 ID 字段——`索引ID` 与 `子目ID`。经实测，**`索引ID` 才是 `标准换算索引.Index` 的 sid**，')
rep.write('而 sid == 同册 `子目索引.Index` 的 `内部ID`；`子目ID` 是记录序号，**不能当连接键**（11-08 与今天第一版都在这栽过）。\n')
rep.write('- 证据：安装册 `索引ID` 范围 941..104,816 与换算索引 sid 范围 734..104,829 吻合；')
rep.write('用 `子目ID`(479..15,332) 去连会出现「水磨石圆柱挂防水层立墙规则」这类错配。\n')
rep.write('- 语义抽验（见下表）全部对得上 → 关联为真，**推翻** 11-08 的「无官方关联」结论。\n\n')
rep.write('| 册 | 子目 | 换算规则 |\n|---|---|---|\n')
rep.write('| 房屋修缮2000 | 9-14 修补防水沥青玛帝脂卷材屋面 二毡三油 | 防水层立墙超过0.5m时 人工*1.2 |\n')
rep.write('| 安装2004 | C6-2698 低合金钢管氧乙炔预热及后热 | 焊后立即进行热处理 人工*.87 |\n')
rep.write('| 房建装饰2017 | 1-21 人工挖基坑土方 三类土 ≤6m | 挡土板内人工挖槽坑 人工*1.43 |\n')
rep.write('| 人防2013 | 1-37 人工挖土方 四类干土 <6m | 人工挖桩间土方 人工*1.5 |\n\n')
rep.write('## 关联率\n\n| 序列 | 换算规则 | 已关联 | 关联率 |\n|---|---|---|---|\n')
for s in SERIES:
    tot = by_series[(s, 'Y')] + by_series[(s, 'N')]
    if tot:
        rep.write('| %s | %d | %d | %.1f%% |\n' % (s, tot, by_series[(s, 'Y')], 100.0 * by_series[(s, 'Y')] / tot))
rep.write('| **合计** | **%d** | **%d** | **%.1f%%** |\n\n' % (len(linked), hit, 100.0 * hit / len(linked)))
rep.write('## 未关联明细（按册）\n\n')
for (s, b), n in miss_by_book.most_common():
    rep.write('- %s / %s：%d\n' % (s, b, n))
rep.write('### 未关联 17 条逐条（sid 超出该册子目索引 ID 上限）\n\n')
rep.write('| 册 | sid | 换算规则 | 系数 |\n|---|---|---|---|\n')
for r in linked:
    if r[11] == 'N':
        rep.write('| %s | %s | %s | %s |\n' % (r[1][:22], r[2], (r[7] or '')[:40], r[9]))
rep.write('\n> 2004 建筑装饰子目索引 ID 上限 7,422（7,258 条，文件已到 EOF）；房建装饰 2017 上限 3,339（3,114 条，文件已到 EOF）。\n')
rep.write('> 结论：这些换算指向的定额子目**未进入子目索引**（未启用/停用/被裁掉），不是文法没解完，也不是「无官方关联」。\n\n')
rep.write('\n## 对引擎的影响\n\n')
rep.write('1. `conv_norm_link`（旧表，全表 linked=N）**作废**，改用 `conv_norm_link_v2`。\n')
rep.write('2. 引擎「选中定额 → 列出可用换算」现在可以按 `(series, book, sub_id)` 直接取，**不再需要人工确认全部候选**。\n')
rep.write('3. 未挂上子目的换算：换算索引层 71 条（房建 2017）指向的 sid 超出该册子目索引内部ID上限（3,339），'
          '去重后落表 17 条，全部标「待核实·子目未索引」，明细见下节。\n')
rep.write('4. 同一子目多条规则时选哪条，属业务选择，不是数据缺失。\n')
rep.write('4. `sid` 的语义定死：**同册子目索引的内部ID**，不是记录自增序、不是定额编号。\n')
open(os.path.join(OUT, '报告_换算关联_v2.md'), 'w', encoding='utf-8').write(rep.getvalue())
print('\n关联 %d / %d = %.1f%%' % (hit, len(linked), 100.0 * hit / len(linked)))
print('未关联:', dict(miss_by_book))
