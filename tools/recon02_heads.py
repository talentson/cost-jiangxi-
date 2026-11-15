# -*- coding: utf-8 -*-
"""批量 dump 2017房建装饰 数据目录关键文件头，输出到一个 UTF-8 报告。"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hexdump import hexdump

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据"
OUT = r"D:\dsh\计价软件\_recon"

FILES = [
    ("子目数据.dat", 0, 384),
    ("子目数据.datEx", 0, 384),
    ("子目索引.Index", 0, 512),
    ("子目索引.IndexEx", 0, 384),
    ("人材机数据.dat", 0, 384),
    ("人材机索引.Index", 0, 512),
    ("标准换算数据.dat", 0, 384),
    ("标准换算索引.Index", 0, 384),
    ("工作内容.dat", 0, 384),
    ("工作内容.Index", 0, 256),
    ("子目基本数据.GSP", 0, 256),
    ("人材机基本数据.GSP", 0, 256),
    ("费率信息.GSP", 0, 256),
    ("子目模板.GSP", 0, 256),
    ("附注信息.dat", 0, 512),
    ("附注信息.Index", 0, 312),
]

def main():
    os.makedirs(OUT, exist_ok=True)
    buf = []
    for fn, off, ln in FILES:
        p = os.path.join(BASE, fn)
        if not os.path.exists(p):
            buf.append("=== %s : MISSING" % fn)
            continue
        sz = os.path.getsize(p)
        with open(p, "rb") as f:
            f.seek(off)
            data = f.read(ln)
        buf.append("")
        buf.append("=" * 100)
        buf.append("=== %s  size=%d  dump off=%d len=%d" % (fn, sz, off, len(data)))
        buf.extend(hexdump(data, off))
    op = os.path.join(OUT, "heads_2017fj.txt")
    with open(op, "w", encoding="utf-8") as fh:
        fh.write("\n".join(buf))
    print("written", op, "lines", len(buf))

if __name__ == "__main__":
    main()
