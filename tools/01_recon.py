# -*- coding: utf-8 -*-
"""P0-3 侦察：清单库 .dat/.Index/.GSP 与费率 GSP、RPT 的头部形态。
只读源文件，输出 <out>/recon.txt。
用法: python 01_recon.py
"""
import os, sys, struct, zlib, base64, io, re

SRC = r"D:\Program Files\Glodon\数据库30.0\江西"
OUT = r"D:\dsh\计价软件\out"
os.makedirs(OUT, exist_ok=True)

FILES = [
    r"清单库\工程量清单项目计量规范(2013-江西)\数据\清单数据.dat",
    r"清单库\工程量清单项目计量规范(2013-江西)\数据\清单索引.Index",
    r"清单库\工程量清单项目计量规范(2013-江西)\数据\清单基本信息.GSP",
    r"清单库\工程量清单项目计量规范(2013-江西)\数据\用户保存信息.GSP",
    r"清单库\工程量清单项目计量规范(2013-江西)\专业对应表.TBL",
    r"清单库\工程量清单项目计量规范(2013-江西)\基础数据\清单专业.xml",
    r"清单库\工程量清单项目计量规范(2013-江西)\GCLBQData.GSP",
    r"清单库\工程量清单项目计量规范(2013-江西)\GTJBQRulesData.GSP",
    r"清单库\工程量清单项目计量规范(2024-江西)\数据\清单数据.dat",
    r"清单库\工程量清单项目计量规范(2024-江西)\数据\清单索引.Index",
    r"清单库\工程量清单项目计量规范(2024-江西)\数据\清单基本信息.GSP",
    r"造价\费率文件_增值税.GSP",
    r"定额库\江西2017序列定额\费率文件_增值税.GSP",
    r"定额库\江西2017序列定额\费率文件_简易计税.GSP",
    r"定额库\江西2017序列定额\税改文件.GSP",
    r"定额库\江西2017序列定额\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据\费率信息.GSP",
    r"报表\GBQ4\2017前台清单报表方案\招标控制价",
]

def hexdump(b, base=0, width=16, limit=512):
    lines = []
    for off in range(0, min(len(b), limit), width):
        chunk = b[off:off+width]
        hx = ' '.join('%02X' % c for c in chunk)
        asc = ''.join(chr(c) if 32 <= c < 127 else ('.' if c < 128 else '?') for c in chunk)
        gbk = ''
        try:
            gbk = chunk.decode('gbk', 'replace')
        except Exception:
            pass
        gbk = ''.join(c if ord(c) >= 32 or c == '\t' else '.' for c in gbk)
        lines.append('%08X  %-47s  |%s|  %s' % (base+off, hx, asc, gbk))
    return '\n'.join(lines)

def sig_scan(b):
    """找 PK / gzip / zlib 头位置"""
    hits = []
    for m in re.finditer(rb'PK\x03\x04', b):
        hits.append(('PKzip', m.start()))
    for m in re.finditer(rb'\x1f\x8b\x08', b):
        hits.append(('gzip', m.start()))
    for m in re.finditer(rb'\x78[\x01\x5e\x9c\xda]', b):
        hits.append(('zlib?', m.start()))
    return hits[:40]

def try_inflate(b, off):
    for wbits in (15, -15, 31):
        try:
            d = zlib.decompressobj(wbits)
            out = d.decompress(b[off:off+4*1024*1024])
            if len(out) > 32:
                return wbits, len(out), out[:64]
        except Exception:
            continue
    return None

def main():
    buf = io.StringIO()
    for rel in FILES:
        p = os.path.join(SRC, rel)
        if os.path.isdir(p):
            buf.write('\n===== DIR %s =====\n' % rel)
            for n in sorted(os.listdir(p))[:40]:
                q = os.path.join(p, n)
                buf.write('   %-70s %10d\n' % (n, os.path.getsize(q)))
            continue
        if not os.path.exists(p):
            buf.write('\n===== MISSING %s =====\n' % rel)
            continue
        b = open(p, 'rb').read()
        buf.write('\n\n===== %s  size=%d (0x%X) =====\n' % (rel, len(b), len(b)))
        buf.write(hexdump(b, 0, 16, 512) + '\n')
        sig = sig_scan(b)
        buf.write('-- sigs: %s\n' % (sig[:12],))
        done = False
        for name, off in sig:
            if name.startswith('zlib') and not done:
                r = try_inflate(b, off)
                buf.write('-- inflate@%d %s %r\n' % (off, r[:2] if r else None, r[2] if r else b''))
                if r:
                    done = True
        # 尾部
        buf.write('-- tail 64:\n' + hexdump(b[-64:], len(b)-64, 16, 64) + '\n')
    txt = buf.getvalue()
    open(os.path.join(OUT, 'recon.txt'), 'w', encoding='utf-8').write(txt)
    print('written', os.path.join(OUT, 'recon.txt'), len(txt))

if __name__ == '__main__':
    main()
