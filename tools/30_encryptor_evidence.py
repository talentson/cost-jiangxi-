# -*- coding: utf-8 -*-
"""B 轨第 5 步：
1) 从 GSPEngine.dll 提取全部含 Encrypt/Decrypt/GSPModel/Password 的字符串与 RTTI 类名上下文
2) 分组/流密码判别：对 GSP 体做 8/16 字节块重复统计（ECB 会有大量重复块；CBC/流密码几乎无）
3) 同密钥文件（费率文件三兄弟 ident 相同）之间的「前缀公共长度」统计，判断是否固定流密钥
"""
import os, io, re, struct
from collections import Counter

DLL = r"D:\dsh\计价软件\out\dll\GSPEngine.dll"
ROOT = r"D:\Program Files\Glodon\数据库30.0\江西"
OUT = r"D:\dsh\计价软件\out"

buf = io.StringIO()
b = open(DLL, 'rb').read()

# 1) 关键字符串
pats = [rb'[ -~]{6,}']
strs = [(m.start(), m.group()) for m in re.finditer(pats[0], b)]
kw = re.compile(rb'(?i)(encrypt|decrypt|password|passwd|gspmodel|cipher|salt|padding|encode|compress|zip|rc4|aes|des|tea)')
hits = [(o, s) for o, s in strs if kw.search(s)]
buf.write('GSPEngine.dll 命中关键词的 ASCII 串 %d 条（去重后按名）：\n' % len(hits))
seen = set(); n = 0
for o, s in hits:
    t = s.decode('latin-1')
    if t in seen:
        continue
    seen.add(t); n += 1
    if n <= 80:
        buf.write('  0x%07X  %s\n' % (o, t))
buf.write('  ...共 %d 条唯一串\n' % n)

# 2) 块重复统计
def blockrep(data, bs):
    blocks = [data[i:i+bs] for i in range(0, len(data) - bs + 1, bs)]
    c = Counter(blocks)
    dup = sum(v - 1 for v in c.values() if v > 1)
    return len(blocks), dup, c.most_common(1)

buf.write('\n== 块重复统计（ECB 特征；CBC/流密码接近 0）==\n')
files = [
    (r"定额库\江西2017序列定额\费率文件_增值税.GSP", 20),
    (r"定额库\江西2017序列定额\费率文件_简易计税.GSP", 20),
    (r"清单库\工程量清单项目计量规范(2013-江西)\数据\清单基本信息.GSP", 20),
    (r"清单库\工程量清单项目计量规范(2013-江西)\GCLBQData.GSP", 20),
]
for rel, off in files:
    d = open(os.path.join(ROOT, rel), 'rb').read()[off:]
    r8 = blockrep(d, 8); r16 = blockrep(d, 16)
    buf.write('%-22s body=%6d  8B块=%5d 重复=%3d  16B块=%5d 重复=%3d\n'
              % (os.path.basename(rel), len(d), r8[0], r8[1], r16[0], r16[1]))

# 3) 同 ident 文件的公共前缀（费率文件三兄弟 ident 都是 1234567812345678）
def lcp(a, b):
    n = min(len(a), len(b)); i = 0
    while i < n and a[i] == b[i]:
        i += 1
    return i

p1 = os.path.join(ROOT, r"定额库\江西2017序列定额\费率文件_增值税.GSP")
p2 = os.path.join(ROOT, r"定额库\江西2017序列定额\税改文件.GSP")
p3 = os.path.join(ROOT, r"定额库\江西2017序列定额\费率文件_简易计税.GSP")
A, B, C = [open(p, 'rb').read()[20:] for p in (p1, p2, p3)]
buf.write('\n== 同 ident（1234567812345678）文件体之间的公共前缀 ==\n')
buf.write('  增值税 vs 税改      LCP = %d 字节（占短者 %.2f%%）\n' % (lcp(A, B), 100.0*lcp(A, B)/min(len(A), len(B))))
buf.write('  增值税 vs 简易计税  LCP = %d 字节（占短者 %.2f%%）\n' % (lcp(A, C), 100.0*lcp(A, C)/min(len(A), len(C))))
buf.write('  税改   vs 简易计税  LCP = %d 字节\n' % lcp(B, C))
buf.write('  → 若为固定流密钥（同 ident），LCP 应覆盖整段公共明文；实测见上\n')

txt = buf.getvalue()
open(os.path.join(OUT, 'gsp_encryptor_rtti.txt'), 'w', encoding='utf-8').write(txt)
print(txt[:8000])
