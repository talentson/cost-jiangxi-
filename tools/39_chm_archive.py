# -*- coding: utf-8 -*-
"""把两本 CHM 解包出的 HTML 归档进 SQLite（HTML 先转 UTF-8 再抽正文），并把取费程序类页面单独落 txt。
- standards\chm17 : 江西17序列定额章节说明及文件汇编（GB2312/GBK）
- standards\chm_qd  : 清单计价相关文件（含 附件1~4 费用组成/标准/计算程序/适用范围）
输出：out\jiangxi.sqlite 的 doc_chm17 / doc_chm_qd 表；out\取费程序_原文\*.txt
"""
import os, re, io, sqlite3, html as htmlmod

CHM17 = r"D:\dsh\计价软件\standards\chm17"
CHMQD = r"D:\dsh\计价软件\standards\chm_qd"
OUT = r"D:\dsh\计价软件\out"
DB = os.path.join(OUT, 'jiangxi.sqlite')
TXT = os.path.join(OUT, '取费程序_原文')
os.makedirs(TXT, exist_ok=True)

def decode_html(b):
    # 有 meta charset 就按声明，否则按 gb18030（GB2312/GBK 超集）→ utf-8 兜底
    m = re.search(rb'charset\s*=\s*["\']?\s*([A-Za-z0-9_\-]+)', b[:2048], re.I)
    encs = []
    if m:
        e = m.group(1).decode('latin-1').lower()
        if e in ('gb2312', 'gbk', 'gb18030'):
            encs = ['gb18030']
        elif e in ('utf-8', 'utf8'):
            encs = ['utf-8']
        else:
            encs = [e]
    encs += ['gb18030', 'utf-8', 'big5']
    for e in encs:
        try:
            return b.decode(e), e
        except Exception:
            continue
    return b.decode('gb18030', 'replace'), 'gb18030(replace)'

def strip_html(s):
    s = re.sub(r'(?is)<(script|style).*?</\1>', ' ', s)
    s = re.sub(r'(?is)<!--.*?-->', ' ', s)
    s = re.sub(r'(?i)</?(p|div|br|tr|li|h[1-6]|table|tbody|thead)[^>]*>', '\n', s)
    s = re.sub(r'(?i)</?(td|th)[^>]*>', ' | ', s)
    s = re.sub(r'(?s)<[^>]+>', ' ', s)
    s = htmlmod.unescape(s)
    s = s.replace('\xa0', ' ').replace('\u3000', ' ')
    lines = [re.sub(r'[ \t]+', ' ', ln).strip(' |') for ln in s.split('\n')]
    lines = [ln for ln in lines if ln]
    return '\n'.join(lines)

def title_of(raw):
    m = re.search(r'(?is)<title[^>]*>(.*?)</title>', raw)
    if m:
        return htmlmod.unescape(re.sub(r'\s+', ' ', m.group(1))).strip()
    return ''

def walk(root):
    for dp, dn, fn in os.walk(root):
        for f in fn:
            if f.lower().endswith(('.html', '.htm')):
                yield os.path.join(dp, f)

conn = sqlite3.connect(DB)
c = conn.cursor()
c.executescript('''
DROP TABLE IF EXISTS doc_chm17;
DROP TABLE IF EXISTS doc_chm_qd;
CREATE TABLE doc_chm17(rel TEXT PRIMARY KEY, title TEXT, enc TEXT, chars INTEGER, text TEXT);
CREATE TABLE doc_chm_qd(rel TEXT PRIMARY KEY, title TEXT, enc TEXT, chars INTEGER, text TEXT);
''')

stats = {'chm17': [0, 0, 0], 'chm_qd': [0, 0, 0]}  # 文件数, 总字符, 空页
key_pages = []
for tag, root, table in (('chm17', CHM17, 'doc_chm17'), ('chm_qd', CHMQD, 'doc_chm_qd')):
    if not os.path.isdir(root):
        print('MISSING', root); continue
    for p in sorted(walk(root)):
        rel = os.path.relpath(p, root)
        b = open(p, 'rb').read()
        raw, enc = decode_html(b)
        txt = strip_html(raw)
        ti = title_of(raw)
        c.execute('INSERT OR REPLACE INTO %s VALUES(?,?,?,?,?)' % table, (rel, ti, enc, len(txt), txt))
        stats[tag][0] += 1
        stats[tag][1] += len(txt)
        if len(txt) < 20:
            stats[tag][2] += 1
        low = rel.lower()
        if any(k in rel for k in ('附件1', '附件2', '附件3', '附件4', '费用计算程序', '费用项目组成', '费用标准')):
            key_pages.append((tag, rel, ti, len(txt), txt))
conn.commit()

print('chm17: 文件 %d，正文合计 %d 字，空/近空 %d' % tuple(stats['chm17']))
print('chm_qd: 文件 %d，正文合计 %d 字，空/近空 %d' % tuple(stats['chm_qd']))
print('\n取费程序相关页面 %d 个：' % len(key_pages))
for tag, rel, ti, n, _ in key_pages:
    print('  [%s] %-58s %-28s %6d 字' % (tag, rel, ti, n))

# 落 txt 供引擎直接用
for tag, rel, ti, n, txt in key_pages:
    safe = re.sub(r'[\\/:*?"<>|]', '_', rel)
    dst = os.path.join(TXT, safe + '.txt')
    with open(dst, 'w', encoding='utf-8') as f:
        f.write('# %s\n# 来源: standards\\%s\\%s\n\n' % (ti, tag, rel))
        f.write(txt)
print('\n已落 out\\取费程序_原文\\ 共 %d 个 txt' % len(key_pages))

# 预览「附件3 费用计算程序表」正文前 2000 字
for tag, rel, ti, n, txt in key_pages:
    if '附件3' in rel or '计算程序' in rel:
        print('\n===== %s =====\n%s' % (rel, txt[:2000]))
        break
conn.close()
