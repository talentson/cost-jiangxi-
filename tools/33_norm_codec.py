# -*- coding: utf-8 -*-
"""P0-1 第 1 步：定额库数值编码（8 字节 base64）标定。
思路：
  1) 统计 子目索引/人材机索引/子目数据 里所有 12 位 base64 记号的出现频次
  2) 最高频记号应是「未设置 = -1」，用三类 8 字节块密码（DES/3DES、TEA、XTEA）
     在候选密钥上逐块解密，评分「解出来像 int64(-1/0/小整数) 或 像 double(工程数量级)」的比例
输出 out\norm_codec_probe.txt
"""
import os, re, io, struct, base64, math
from collections import Counter
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
import warnings; warnings.filterwarnings('ignore')

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据"
OUT = r"D:\dsh\计价软件\out"

TOK = re.compile(rb'[A-Za-z0-9+/]{11}=')

buf = io.StringIO()
cnt = Counter()
for fn in ('子目索引.Index', '人材机索引.Index', '子目数据.dat', '人材机数据.dat',
           '标准换算索引.Index', '工作内容.Index'):
    p = os.path.join(BASE, fn)
    if not os.path.exists(p):
        continue
    b = open(p, 'rb').read()
    toks = TOK.findall(b)
    c = Counter(toks)
    cnt.update(c)
    buf.write('%-18s size=%8d  12位base64记号 %7d 个, 去重 %6d\n' % (fn, len(b), len(toks), len(c)))
buf.write('\n全册记号去重 %d 个；top 12:\n' % len(cnt))
for t, n in cnt.most_common(12):
    buf.write('  %-14s %8d\n' % (t.decode(), n))

def b64_8(tok):
    raw = base64.b64decode(tok)
    return raw if len(raw) == 8 else None

def sane(raw):
    """给 8 字节打分：优先 int64 小值，其次 double 工程数量级"""
    score = 0
    v = struct.unpack('<q', raw)[0]
    if v in (-1, 0):
        score = 100
    elif 1 <= v <= 10**7:
        score = 90
    elif -10**7 <= v < 0:
        score = 60
    d = struct.unpack('<d', raw)[0]
    if math.isfinite(d) and abs(d) < 10**9 and abs(d) > 1e-9:
        if abs(d * 100 - round(d * 100)) < 1e-6:
            score = max(score, 70)
        else:
            score = max(score, 40)
    return score

# --- 块密码候选 ---
def des_dec(key, data):
    try:
        c = Cipher(algorithms.TripleDES(key), modes.ECB())
        d = c.decryptor()
        return d.update(data) + d.finalize()
    except Exception:
        return None

def tea_dec(key, data, rounds=32, xt=False):
    if len(key) != 16 or len(data) != 8:
        return None
    v0, v1 = struct.unpack('<II', data)
    k = struct.unpack('<4I', key)
    delta = 0x9E3779B9
    if xt:
        s = 0
        for _ in range(rounds):
            v0 = (v0 - (((v1 << 4) + k[0]) ^ (v1 + s) ^ ((v1 >> 5) + k[1]))) & 0xFFFFFFFF
            v1 = (v1 - (((v0 << 4) + k[2]) ^ (v0 + s) ^ ((v0 >> 5) + k[3]))) & 0xFFFFFFFF
            s = (s + delta) & 0xFFFFFFFF
        # 注：XTEA 加密是先 v0 后 v1、每轮加 delta，这里按「先反 v1 再 v0」对称实现
        v0, v1 = struct.unpack('<II', data)
        s = (delta * rounds) & 0xFFFFFFFF
        for _ in range(rounds):
            v1 = (v1 - (((v0 << 4) + k[2]) ^ (v0 + s) ^ ((v0 >> 5) + k[3]))) & 0xFFFFFFFF
            v0 = (v0 - (((v1 << 4) + k[0]) ^ (v1 + s) ^ ((v1 >> 5) + k[1]))) & 0xFFFFFFFF
            s = (s - delta) & 0xFFFFFFFF
    else:
        s = (delta * rounds) & 0xFFFFFFFF
        for _ in range(rounds):
            v1 = (v1 - (((v0 << 4) + k[2]) ^ (v0 + s) ^ ((v0 >> 5) + k[3]))) & 0xFFFFFFFF
            v0 = (v0 - (((v1 << 4) + k[0]) ^ (v1 + s) ^ ((v1 >> 5) + k[1]))) & 0xFFFFFFFF
            s = (s - delta) & 0xFFFFFFFF
    return struct.pack('<II', v0, v1)

KEYS = [
    b'12345678', b'1234567812345678', b'0123456789abcdef', b'88888888', b'00000000',
    b'Glodon\x00\x00', b'glodon\x00\x00', b'GRANDSoft', b'grandsoft', b'GLDKEY01',
    b'\x00'*8, b'\xff'*8, b'\x01\x02\x03\x04\x05\x06\x07\x08', b'abcdefgh',
    b'1@#$\x00\x00\x00\x00', b'GLD\x00\x00\x00\x00\x00',
]
KEYS16 = [k.ljust(16, b'\0')[:16] for k in KEYS] + [b'\x00'*16, b'1234567812345678']

top = [t for t, n in cnt.most_common(40)]
buf.write('\n== 候选密钥评分（取 top40 记号，平均分/满分 100）==\n')
best = []
for k in KEYS:
    for ksz in (8, 16, 24):
        kk = (k * 3)[:ksz]
        scores = []
        for t in top:
            raw = b64_8(t)
            if not raw:
                continue
            o = des_dec(kk, raw)
            if o:
                scores.append(sane(o))
        if scores:
            best.append((sum(scores)/len(scores), 'DES-%d key=%r' % (ksz*8, k)))
for k in KEYS16:
    for xt in (False, True):
        scores = []
        for t in top:
            raw = b64_8(t)
            if not raw:
                continue
            o = tea_dec(k, raw, xt=xt)
            if o:
                scores.append(sane(o))
        if scores:
            best.append((sum(scores)/len(scores), '%s key=%r' % ('XTEA' if xt else 'TEA', k)))
best.sort(key=lambda x: -x[0])
for sc, desc in best[:10]:
    buf.write('  平均分 %6.1f  %s\n' % (sc, desc))
buf.write('\n最高分 %s -> 若接近 100 即为可用密钥；若都在 30~50 区间则说明不是这些经典算法/密钥\n'
          % (repr(best[0]) if best else 'None'))

# 顺便看 -1 假设：DES 未知时，8 字节块自身的统计特征
buf.write('\n== top8 记号原始 8 字节（LE 视图）==\n')
for t in top[:8]:
    raw = b64_8(t)
    buf.write('  %-14s %s  int64=%d  double=%g\n' % (t.decode(), raw.hex(' '),
              struct.unpack('<q', raw)[0], struct.unpack('<d', raw)[0]))

txt = buf.getvalue()
open(os.path.join(OUT, 'norm_codec_probe.txt'), 'w', encoding='utf-8').write(txt)
print(txt[:6000])
