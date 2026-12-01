# -*- coding: utf-8 -*-
"""解析 人材机索引.Index：编号(ASCII) ↔ 名称(GBK) ↔ token 三元组（只读）。

实测记录结构（房建2017 人材机索引.Index）：
    i32 记录序号 | len+编号ASCII | len+名称GBK | i32 类型/标志 | len+token(base64)
输出：_recon/token_index_anchors.txt + token_index_anchors.tsv（供密码学验证阶段复用）
"""
from __future__ import annotations

import base64
import io
import os
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

BOOK = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)"
IDX = os.path.join(BOOK, "数据", "人材机索引.Index")
OUT = r"D:\dsh\计价软件\_recon"


def parse_index(d: bytes):
    out, i, n = [], 0, len(d)
    while i + 2 < n:
        rec_id = struct.unpack_from("<i", d, i)[0]
        i += 4
        # 编号
        if i >= n:
            break
        lc = d[i]; i += 1
        code = d[i:i + lc]; i += lc
        # 名称
        if i >= n:
            break
        ln = d[i]; i += 1
        name = d[i:i + ln]; i += ln
        # i32 标志
        flag = struct.unpack_from("<i", d, i)[0]; i += 4
        # token
        if i >= n:
            break
        lt = d[i]; i += 1
        tok = d[i:i + lt]; i += lt
        try:
            code_s = code.decode("ascii")
            name_s = name.decode("gbk")
            tok_s = tok.decode("ascii")
        except UnicodeDecodeError:
            break
        out.append({"id": rec_id, "code": code_s, "name": name_s,
                    "flag": flag, "tok": tok_s})
    return out


def main() -> int:
    d = open(IDX, "rb").read()
    rows = parse_index(d)
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n"); print(s)

    p("解析记录数:", len(rows), " 文件字节:", len(d))
    p("\n前 25 条锚点：")
    for r in rows[:25]:
        raw = base64.b64decode(r["tok"] + "=" * (-len(r["tok"]) % 2))
        p("  id=%-9d code=%-10s flag=%-6d tok=%-14s raw=%s name=%s"
          % (r["id"], r["code"], r["flag"], r["tok"], raw.hex(" "), r["name"][:24]))

    # 一致性检查
    code2tok, tok2code = {}, {}
    dup_code, dup_tok = [], []
    for r in rows:
        if r["code"] in code2tok and code2tok[r["code"]] != r["tok"]:
            dup_code.append(r["code"])
        code2tok.setdefault(r["code"], r["tok"])
        if r["tok"] in tok2code and tok2code[r["tok"]] != r["code"]:
            dup_tok.append(r["tok"])
        tok2code.setdefault(r["tok"], r["code"])
    p("\n编号唯一 token 冲突:", len(dup_code), " token 唯一编号冲突:", len(dup_tok))

    # 编号长度分布
    from collections import Counter
    p("编号长度分布:", Counter(len(r["code"]) for r in rows).most_common())
    p("flag 分布 top:", Counter(r["flag"] for r in rows).most_common(10))

    os.makedirs(OUT, exist_ok=True)
    tsv = os.path.join(OUT, "token_index_anchors.tsv")
    with open(tsv, "w", encoding="utf-8") as f:
        f.write("code\tname\tflag\ttok\trawhex\n")
        for r in rows:
            raw = base64.b64decode(r["tok"] + "=" * (-len(r["tok"]) % 2))
            f.write("%s\t%s\t%d\t%s\t%s\n" % (
                r["code"], r["name"], r["flag"], r["tok"], raw.hex()))
    open(os.path.join(OUT, "token_index_anchors.txt"), "w", encoding="utf-8").write(buf.getvalue())
    p("\nwritten:", tsv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
