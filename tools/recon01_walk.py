# -*- coding: utf-8 -*-
"""侦察 Glodon 数据库目录树 + 关键文件头。UTF-8 输出到 _recon/。"""
import os, sys, binascii

ROOT = r"D:\Program Files\Glodon\数据库30.0"
OUT = r"D:\dsh\计价软件\_recon"

def walk(root, maxdepth=7):
    for dirpath, dirnames, filenames in os.walk(root):
        depth = dirpath[len(root):].count(os.sep)
        if depth > maxdepth:
            dirnames[:] = []
            continue
        print(dirpath)
        for f in sorted(filenames):
            p = os.path.join(dirpath, f)
            try:
                sz = os.path.getsize(p)
            except Exception:
                sz = -1
            print("    %10d  %s" % (sz, f))

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    buf = []
    def out(s=""):
        buf.append(s)
    print = lambda *a: out(" ".join(str(x) for x in a))
    print("ROOT =", ROOT)
    print("exists:", os.path.isdir(ROOT))
    if os.path.isdir(ROOT):
        walk(ROOT)
    with open(os.path.join(OUT, "tree.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(buf))
    print("LINES", len(buf))
