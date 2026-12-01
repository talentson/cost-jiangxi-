# -*- coding: utf-8 -*-
"""全序列 token→名称 全局映射 + 2017 子目 token 覆盖测算（只读）。

扫描 数据库30.0 下所有序列/册的：
  - 人材机数据.dat：正则抽取 名称GBK ↔ token
  - 人材机索引.Index：顺序解析 编号/名称/token 三元组
输出：
  _recon/global_token_map.tsv  token -> 名称（首个非空来源）
  _recon/global_token_coverage.txt  各 2017 册子目 token 覆盖率
"""
from __future__ import annotations

import glob
import io
import os
import re
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\定额库"
OUT = r"D:\dsh\计价软件\_recon"

TOK_RE = re.compile(rb"-1&([A-Za-z0-9+/=]{12})")
REC_RE = re.compile(
    rb"\x00([\x02-\x20])([\xb0-\xf7][\xa1-\xfe]{0,40}?)\x00?\x00?([\x01-\x04])"
    rb"\x00\x00\x00[\x00-\xff]{0,6}?#1=-?\d+&([A-Za-z0-9+/=]{12})")


def parse_index_triples(d: bytes):
    """人材机索引.Index: i32 id | len+code | len+name | i32 flag | len+token"""
    out, i, n = [], 0, len(d)
    while i + 2 < n:
        try:
            i += 4
            lc = d[i]; i += 1
            code = d[i:i + lc]; i += lc
            ln = d[i]; i += 1
            name = d[i:i + ln]; i += ln
            struct.unpack_from("<i", d, i); i += 4
            lt = d[i]; i += 1
            tok = d[i:i + lt]; i += lt
            out.append((tok.decode("ascii"), name.decode("gbk"), code.decode("ascii")))
        except Exception:
            break
    return out


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n"); print(s)

    token2name: dict[str, str] = {}
    token2src: dict[str, str] = {}
    n_dat = n_idx = 0

    for dat in sorted(glob.glob(os.path.join(ROOT, "*", "定额库", "*", "数据", "人材机数据.dat"))):
        book = dat.split(os.sep)[-3]
        d = open(dat, "rb").read()
        cnt = 0
        for m in REC_RE.finditer(d):
            try:
                name = m.group(2).decode("gbk").strip()
            except UnicodeDecodeError:
                continue
            tok = m.group(4).decode()
            if name and tok not in token2name:
                token2name[tok] = name
                token2src[tok] = book[:20]
            cnt += 1
        n_dat += 1
        p("dat  %-44s 记录 %5d" % (book[:42], cnt))

    for idx in sorted(glob.glob(os.path.join(ROOT, "*", "定额库", "*", "数据", "人材机索引.Index"))):
        book = idx.split(os.sep)[-3]
        d = open(idx, "rb").read()
        cnt = 0
        for tok, name, code in parse_index_triples(d):
            if name and tok not in token2name:
                token2name[tok] = name
                token2src[tok] = book[:20]
            cnt += 1
        n_idx += 1
        p("idx  %-44s 记录 %5d" % (book[:42], cnt))

    p("\n全局 token→名称: %d（来自 %d dat + %d idx）" % (len(token2name), n_dat, n_idx))

    # 2017 覆盖测算
    p("\n== 2017 各册子目 token 覆盖 ==")
    for zm in sorted(glob.glob(os.path.join(ROOT, "江西2017序列定额", "定额库", "*", "数据", "子目数据.dat"))):
        book = zm.split(os.sep)[-3]
        d = open(zm, "rb").read()
        toks = set(m.group(1).decode() for m in TOK_RE.finditer(d))
        hit = toks & set(token2name)
        p("  %-40s 唯一token %5d  覆盖 %5d (%.1f%%)  未解 %5d" % (
            book[:38], len(toks), len(hit), 100.0 * len(hit) / max(1, len(toks)),
            len(toks - set(token2name))))

    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "global_token_map.tsv"), "w", encoding="utf-8") as f:
        f.write("tok\tname\tsource\n")
        for t, nm in sorted(token2name.items()):
            f.write("%s\t%s\t%s\n" % (t, nm, token2src.get(t, "")))
    open(os.path.join(OUT, "global_token_coverage.txt"), "w", encoding="utf-8").write(buf.getvalue())
    p("\nwritten global_token_map.tsv / global_token_coverage.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
