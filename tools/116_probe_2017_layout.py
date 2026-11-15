# -*- coding: utf-8 -*-
"""2017 消耗量探测二：子目数据.dat / .datEx / 人材机数据.dat 的记录布局与数值编码。

关注：
  1) 是否 length-prefixed GBK 文本（明文名称/单位/说明）
  2) 数值是 ASCII 十进制、IEEE double，还是 8 字节编码 token
  3) 子目数据.dat 与 .datEx 的差异（Ex 是扩展还是同构）
"""
import os, re, struct, collections

D = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据"


def show(path, n=600):
    raw = open(path, 'rb').read()
    print('\n== %s  %d 字节' % (os.path.basename(path), len(raw)))
    seg = raw[:n]
    print('  GBK:', seg.decode('gbk', 'replace').replace('\x00', '.'))
    print('  HEX:', seg[:120].hex(' '))
    # 结构化尝试：u8 len + GBK 串
    pos = 0
    items = []
    while pos < len(seg) and len(items) < 14:
        ln = seg[pos]
        if 1 <= ln <= 60:
            try:
                t = seg[pos + 1:pos + 1 + ln].decode('gbk')
                if all(ord(c) >= 32 for c in t):
                    items.append(('str', t))
                    pos += 1 + ln
                    continue
            except Exception:
                pass
        items.append(('byte', '%02X' % seg[pos]))
        pos += 1
    print('  顺序解析前 14 项:', items)

    # 全文件统计
    ascii_dec = len(re.findall(rb'(?<![\d.])\d{1,6}\.\d{1,4}(?![\d.])', raw))
    b64tok = len(re.findall(rb'[A-Za-z0-9+/]{8}=?', raw))
    u16s = sum(1 for i in range(0, len(raw) - 1, 2) if 1 <= struct.unpack_from('<H', raw, i)[0] <= 60000)
    ints = []
    for i in range(0, len(raw) - 3):
        v = struct.unpack_from('<I', raw, i)[0]
        if v in (1, 2, 3, 4, 5, 10, 100):
            ints.append(v)
    print('  ASCII 十进制模式 %d；8 字符 base64 token %d；u16(1..60000) %d/%d'
          % (ascii_dec, b64tok, u16s, len(raw) // 2))


for f in ('子目数据.dat', '子目数据.datEx', '人材机数据.dat', '人材机基本数据.GSP', '子目基本数据.GSP'):
    p = os.path.join(D, f)
    if os.path.exists(p):
        show(p)
