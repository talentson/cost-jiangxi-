# -*- coding: utf-8 -*-
"""L5 发布包核验（双清单口径，Chief 2026-11-11 定）。

判据（不是「清单条数 == 包内文件数」，而是「各自覆盖声明范围 + 合并不遗漏」）
------------------------------------------------------------------------
  · `SHA256SUMS.txt`      只覆盖 **代码与配置**（tools/、bat、md、selftest …）
  · `DATA_SHA256SUMS.txt` 只覆盖 **数据底座**（out/gld.sqlite、示例 project.db、XSD、登记表 …）
  · ① 两份清单各自内部一致：文件都在、字节数一致、sha256 一致
  · ② 两份清单不得有重复条目（同一文件出现在两份 = 声明冲突）
  · ③ 合并后必须覆盖包内全部文件（除两份清单本身）——有遗漏就是「引用不遗漏」不成立
  · ④ 代码清单不得混入数据件（`out/` 下除配置外）——否则「代码漂移」与「底座漂移」又混成一个信号
  · ⑤ 包内无字节码（*.pyc / __pycache__）

退出码：0 = PASS；1 = 有判据不成立；2 = 数据清单未出/不可解析（未实施，不判绿）。
用法：python tools\\qa\\qa_release_manifest.py [--release release]
"""

import argparse
import hashlib
import os
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.abspath(os.path.join(HERE, "..", ".."))
CODE_MAN = "SHA256SUMS.txt"
DATA_MAN = "DATA_SHA256SUMS.txt"
LINES = []
DATA_PREFIX = ("out/",)          # 数据件判定：out/ 下的非配置类


def emit(tag, name, detail=""):
    LINES.append((tag, name, detail))
    print("[%-4s] %-42s %s" % (tag, name[:42], detail[:150]))


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_manifest(path):
    """→ (entries[(sha,size,path)], comments, bad)"""
    entries, comments, bad = [], 0, 0
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f:
            ln = ln.strip()
            if not ln:
                continue
            if ln.startswith("#"):
                comments += 1
                continue
            parts = ln.split(None, 2)
            if len(parts) < 3:
                bad += 1
                continue
            entries.append((parts[0], parts[1], parts[2].lstrip("*").strip().replace("\\", "/")))
    return entries, comments, bad


def verify(rel, entries):
    missing, size_bad, sha_bad = [], [], []
    for h, size, path in entries:
        p = os.path.join(rel, path.replace("/", os.sep))
        if not os.path.exists(p):
            missing.append(path)
            continue
        if str(os.path.getsize(p)) != size:
            size_bad.append("%s 清单%s 实物%s" % (path, size, os.path.getsize(p)))
        if sha256(p) != h:
            sha_bad.append(path)
    return missing, size_bad, sha_bad


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--release", default=os.path.join(WS, "release"))
    a = ap.parse_args(argv)
    rel = a.release
    code_p = os.path.join(rel, CODE_MAN)
    data_p = os.path.join(rel, DATA_MAN)

    if not os.path.exists(code_p):
        print("L5_RESULT=UNVERIFIED reason=缺 %s" % CODE_MAN)
        return 2
    code, c_com, c_bad = read_manifest(code_p)
    emit("INFO", "代码清单", "%d 条（注释 %d、异常 %d）；生成时间 %s"
         % (len(code), c_com, c_bad,
            datetime.fromtimestamp(os.path.getmtime(code_p)).strftime("%Y-%m-%d %H:%M:%S")))
    m, s, h = verify(rel, code)
    emit("PASS" if not m else "FAIL", "L5-01 代码清单：文件都在", "缺 %d 个%s"
         % (len(m), ("：" + "、".join(m[:3])) if m else ""))
    emit("PASS" if not s else "FAIL", "L5-02 代码清单：字节数一致", "不符 %d 个%s"
         % (len(s), ("：" + "; ".join(s[:2])) if s else ""))
    emit("PASS" if not h else "FAIL", "L5-03 代码清单：sha256 一致", "不符 %d 个%s"
         % (len(h), ("：" + "、".join(h[:3])) if h else ""))

    code_data_mixed = [p for _h, _s, p in code if p.startswith(DATA_PREFIX)]
    emit("PASS" if not code_data_mixed else "GAP ", "L5-04 代码清单不混数据件",
         "%d 条落在 out/ 下%s" % (len(code_data_mixed), ("：" + "、".join(code_data_mixed[:3]))
                                if code_data_mixed else "（范围干净）"))

    if not os.path.exists(data_p):
        emit("GAP ", "L5-05 数据清单存在", "缺 %s —— 底座漂移核不出来（未实施）" % DATA_MAN)
        print("\nL5_RESULT=UNVERIFIED reason=数据清单 %s 未出，无法分别判「代码漂移 / 底座漂移」" % DATA_MAN)
        return 2
    data, d_com, d_bad = read_manifest(data_p)
    emit("INFO", "数据清单", "%d 条（注释 %d、异常 %d）；生成时间 %s"
         % (len(data), d_com, d_bad,
            datetime.fromtimestamp(os.path.getmtime(data_p)).strftime("%Y-%m-%d %H:%M:%S")))
    m2, s2, h2 = verify(rel, data)
    emit("PASS" if not m2 else "FAIL", "L5-05 数据清单：文件都在", "缺 %d 个%s"
         % (len(m2), ("：" + "、".join(m2[:3])) if m2 else ""))
    emit("PASS" if not s2 else "FAIL", "L5-06 数据清单：字节数一致", "不符 %d 个" % len(s2))
    emit("PASS" if not h2 else "FAIL", "L5-07 数据清单：sha256 一致", "不符 %d 个%s"
         % (len(h2), ("：" + "、".join(h2[:3])) if h2 else ""))

    cset = {p for _h, _s, p in code}
    dset = {p for _h, _s, p in data}
    dup = sorted(cset & dset)
    emit("PASS" if not dup else "FAIL", "L5-08 两份清单无重复条目", "重复 %d 个%s"
         % (len(dup), ("：" + "、".join(dup[:3])) if dup else ""))

    actual, pyc, pycache = set(), 0, 0
    for root, dirs, files in os.walk(rel):
        if "__pycache__" in dirs:
            pycache += 1
        for f in files:
            rp = os.path.relpath(os.path.join(root, f), rel).replace("\\", "/")
            if rp in (CODE_MAN, DATA_MAN):
                continue
            if f.lower().endswith(".pyc"):
                pyc += 1
                continue
            actual.add(rp)
    uncovered = sorted(actual - (cset | dset))
    emit("PASS" if not uncovered else "FAIL", "L5-09 合并覆盖包内全部文件",
         "覆盖 %d/%d；遗漏 %d 个%s" % (len(actual) - len(uncovered), len(actual), len(uncovered),
                                    ("：" + "、".join(uncovered[:5])) if uncovered else ""))
    emit("PASS" if pyc == 0 and pycache == 0 else "FAIL", "L5-10 包内无字节码",
         "*.pyc %d，__pycache__ %d" % (pyc, pycache))

    bad = [x for x in LINES if x[0] == "FAIL"]
    gaps = [x for x in LINES if x[0].strip() == "GAP"]
    print("\nL5_RESULT=%s 判据 FAIL %d 条 / GAP %d 条；代码 %d 条、数据 %d 条、包内 %d 文件"
          % ("PASS" if not bad else "FAIL", len(bad), len(gaps), len(code), len(data), len(actual)))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
