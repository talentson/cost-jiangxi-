# -*- coding: utf-8 -*-
"""判定 token 的明文到底是不是本册编号（只读）。

在 2001/2004/2017/人防 各套的人材机索引.Index 里定位同一批 token，
比较它们对应的编号/名称/自增 ID：
  - 若各册编号相同  -> token = F(编号)，算法未破，继续攻 F 有意义；
  - 若编号不同      -> token 编码的是跨册同一实体的全局 ID，明文不在本机，
                        静态逆向无法从 token 还原名称，须转动态或外部映射。
输出 _recon/token_scope.txt
"""
from __future__ import annotations

import glob
import io
import os
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\定额库"
OUT = r"D:\dsh\计价软件\_recon"
PROBE = ["wznzD/urwb8=", "YcoUg8b2uH0=", "nI5CC70H/Qo="]


def parse(fn):
    d = open(fn, "rb").read()
    rows, i, n = [], 0, len(d)
    while i + 6 < n:
        rid = struct.unpack_from("<i", d, i)[0]; i += 4
        lc = d[i]; i += 1
        code = d[i:i + lc]; i += lc
        ln = d[i]; i += 1
        name = d[i:i + ln]; i += ln
        i += 4
        lt = d[i]; i += 1
        tok = d[i:i + lt]; i += lt
        try:
            rows.append((rid & 0xFFFFFFFF, code.decode("ascii", "replace"),
                         name.decode("gbk", "replace"), tok.decode("ascii", "replace")))
        except Exception:
            break
    return rows


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    files = sorted(glob.glob(os.path.join(ROOT, "**", "人材机索引.Index"), recursive=True))
    p("找到 %d 个人材机索引.Index\n" % len(files))

    table = {}
    for fn in files:
        rel = os.path.relpath(fn, ROOT)
        try:
            rows = parse(fn)
        except Exception as e:
            p("解析失败 %s: %s" % (rel, e))
            continue
        idx = {t: (rid, code, name) for rid, code, name, t in rows}
        table[rel] = idx
        p("%-58s %5d 条" % (rel, len(rows)))

    p("\n" + "=" * 96)
    for tok in PROBE:
        p("\ntoken %s" % tok)
        codes = {}
        for rel, idx in table.items():
            if tok in idx:
                rid, code, name = idx[tok]
                p("   %-56s id=%-7d code=%-10s name=%s" % (rel, rid, code, name))
                codes.setdefault(code, []).append(rel)
        if not codes:
            p("   （各册均未出现）")
            continue
        p("   -> 不同编号数 = %d : %s" % (len(codes), ", ".join(codes.keys())))
        if len(codes) == 1:
            p("   -> 判定：各册编号一致，token 是编号的确定性函数 F(code)")
        else:
            p("   -> 判定：编号随册变化，token 编码的是跨册全局实体 ID")

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "token_scope.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
