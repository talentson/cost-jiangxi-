# -*- coding: utf-8 -*-
"""2024 清单库明文取证（二）：加密头 + 内容指引.dat 记录结构 + 校验.html 计数。

目的：证明 2024 明文只给「清单编码+名称（索引）」与「项目特征/工作内容（内容指引）」，
     计量单位与工程量计算规则只在加密的 清单数据.dat / 清单基本信息.GSP 里，明文不可得。
"""
import os, struct, re

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\清单库\工程量清单项目计量标准(2024-江西)"


def head(p, n=72):
    raw = open(p, 'rb').read()
    return raw[:n]


for rel in [r'数据\清单数据.dat', r'数据\清单基本信息.GSP', r'数据\用户保存信息.GSP']:
    p = os.path.join(BASE, rel)
    h = head(p)
    print('%s\n  头 32B: %s' % (rel, h[:32].hex(' ')))
    print('  可打印: %r' % re.sub(rb'[^\x20-\x7e]', b'.', h).decode('ascii'))

print('\n== 内容指引.Index / .dat ==')
idx = open(os.path.join(BASE, r'指引库\江西24清单指引-17序列\内容指引.Index'), 'rb').read()
print('Index size %d = %d 条 8 字节对' % (len(idx), len(idx) // 8))
pairs = [struct.unpack_from('<II', idx, i) for i in range(0, len(idx) - 7, 8)]
print('前 8 对:', pairs[:8])
print('ID 范围 %d..%d' % (min(a for a, _ in pairs), max(a for a, _ in pairs)))

dat = open(os.path.join(BASE, r'指引库\江西24清单指引-17序列\内容指引.dat'), 'rb').read()
print('dat size %d' % len(dat))
for sid, off in pairs[:6]:
    seg = dat[off:off + 260]
    # 记录体里通常 4 字节长度 + GBK
    j = 0
    chunks = []
    while j + 4 <= len(seg) and len(chunks) < 6:
        ln = struct.unpack_from('<I', seg, j)[0]
        if 0 < ln < 200 and j + 4 + ln <= len(seg):
            try:
                t = seg[j + 4:j + 4 + ln].decode('gbk')
                if all(ord(c) >= 32 for c in t):
                    chunks.append(t)
                    j += 4 + ln
                    continue
            except Exception:
                pass
        chunks.append('0x%02X' % seg[j])
        j += 1
    print('  id=%-4d off=%-5d 片段: %r' % (sid, off, chunks[:4]))

print('\n== 校验.html ==')
html = open(os.path.join(BASE, r'数据\校验.html'), 'rb').read().decode('gbk', 'replace')
plain = re.sub(r'<[^>]+>', ' ', html)
plain = re.sub(r'\s+', ' ', plain)
print(plain[:1200])
