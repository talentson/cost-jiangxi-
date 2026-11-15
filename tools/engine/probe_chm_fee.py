# -*- coding: utf-8 -*-
"""1) 尝试用 hh.exe -decompile 解 Glodon 的 CHM 汇编（含 17 序列定额说明/费用定额文件）；
2) 扫 out\fee_plain 里哪些明文 XML 带可解压数据体。
"""
import os
import re
import struct
import subprocess
import sys

CHM_SRC = (r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额"
           r"\江西17序列定额章节说明及文件汇编.chm")
CHM_OUT = r"D:\dsh\计价软件\_tmp\chm_out"
FEE_PLAIN = r"D:\dsh\计价软件\out\fee_plain"


def decompile_chm():
    os.makedirs(CHM_OUT, exist_ok=True)
    print("CHM exists:", os.path.exists(CHM_SRC), os.path.getsize(CHM_SRC))
    for exe in (r"C:\Windows\hh.exe", r"C:\Windows\System32\hh.exe"):
        if not os.path.exists(exe):
            continue
        p = subprocess.run([exe, "-decompile", CHM_OUT, CHM_SRC],
                           capture_output=True, timeout=300)
        print("hh rc=%s out=%r err=%r" % (p.returncode,
              p.stdout[-300:], p.stderr[-300:]))
    files = []
    for root, _dirs, names in os.walk(CHM_OUT):
        for n in names:
            files.append(os.path.join(root, n))
    print("CHM_FILES=%d" % len(files))
    for f in files[:40]:
        print("  %8d %s" % (os.path.getsize(f), os.path.relpath(f, CHM_OUT)))
    return files


def scan_fee_plain():
    print("\n--- fee_plain 结构 ---")
    for name in sorted(os.listdir(FEE_PLAIN)):
        p = os.path.join(FEE_PLAIN, name)
        raw = open(p, "rb").read()
        text = raw.decode("utf-8", "replace")
        tags = sorted(set(re.findall(r"<a:DisplayName>([^<]{1,20})</a:DisplayName>", text)))
        has_comp = "CompressData" in text
        has_rec = "<o:Records>" in text
        print("%-58s %6d  comp=%s rec=%s  tables=%s"
              % (name, len(raw), has_comp, has_rec, tags[:4]))


if __name__ == "__main__":
    decompile_chm()
    scan_fee_plain()
