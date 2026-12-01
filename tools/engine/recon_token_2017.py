# -*- coding: utf-8 -*-
"""2017 定额库 token 结构侦察（只读，不写库）。

目标：搞清 `-1&<token>` 里 token 的编码与结构，为后续定位真实变换链提供锚点。
输入：人材机数据.dat / 子目数据.dat（房建2017）。
输出：_recon/token_structure.txt（可复现证据）。
"""
from __future__ import annotations

import base64
import glob
import io
import os
import re
import struct
import sys
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")

GSP_ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库"
OUT = r"D:\dsh\计价软件\_recon"

TOK_RE = re.compile(rb"-1&([A-Za-z0-9+/=]{12})")
# 记录锚点：00 <len> <GBK 名称> <i32 类型>
REC_RE = re.compile(
    rb"\x00([\x01-\x40])([\x81-\xfe][\x00-\xfe]{1,50}?)\x00"
)


def b64tok(t: bytes) -> bytes | None:
    try:
        return base64.b64decode(t, validate=True)
    except Exception:
        return None


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    files = sorted(glob.glob(os.path.join(GSP_ROOT, "*房屋建筑*", "数据", "*.dat")))
    p("房建2017 dat 文件：")
    for f in files:
        p("  ", os.path.basename(os.path.dirname(f)), os.path.basename(f),
          os.path.getsize(f))

    rc_path = next((f for f in files if os.path.basename(f) == "人材机数据.dat"), None)
    zm_path = next((f for f in files if os.path.basename(f) == "子目数据.dat"), None)
    assert rc_path and zm_path, "未找到人材机/子目数据.dat"

    rc = open(rc_path, "rb").read()
    zm = open(zm_path, "rb").read()

    # ---- 1. token 原始字节统计（人材机）----
    rc_toks = [m.group(1) for m in TOK_RE.finditer(rc)]
    zm_toks = [m.group(1) for m in TOK_RE.finditer(zm)]
    p("\n== token 计数 ==")
    p("  人材机 token 出现次数:", len(rc_toks), " 唯一:", len(set(rc_toks)))
    p("  子目   token 出现次数:", len(zm_toks), " 唯一:", len(set(zm_toks)))

    raw = {}
    bad = []
    for t in set(rc_toks) | set(zm_toks):
        r = b64tok(t)
        if r is None or len(r) != 8:
            bad.append((t.decode(), None if r is None else len(r)))
        else:
            raw[t.decode()] = r
    p("  base64 解码非 8 字节的 token:", bad[:10], " 共", len(bad))

    # 字节位置直方图
    pos_hist = [Counter() for _ in range(8)]
    ent = []
    for r in raw.values():
        for i, b in enumerate(r):
            pos_hist[i][b] += 1
    p("\n== 原始字节每位置：不同字节数 / 最常见值 ==")
    for i, c in enumerate(pos_hist):
        top = c.most_common(3)
        p("  byte%d: 不同=%3d  top=%s" % (i, len(c),
          [(hex(k), v) for k, v in top]))

    # ---- 2. 锚点记录：名称 + 邻近 i32 + token ----
    p("\n== 人材机记录锚点（前 30 条）==")
    anchors = []
    for m in REC_RE.finditer(rc):
        ln, name_b = m.group(1)[0], m.group(2)
        try:
            name = name_b.decode("gbk")
        except UnicodeDecodeError:
            continue
        if not any("\u4e00" <= ch <= "\u9fff" for ch in name):
            continue
        rec_start = m.start()
        window = rc[rec_start:rec_start + 96]
        tm = TOK_RE.search(window)
        tok = tm.group(1).decode() if tm else None
        # 名称后 4 个 i32
        after = rc[m.end():m.end() + 32]
        i32s = list(struct.unpack_from("<8i", after, 0)) if len(after) >= 32 else []
        anchors.append({"name": name, "i32": i32s, "tok": tok,
                        "raw": raw.get(tok) if tok else None})
        if len(anchors) <= 30:
            p("  %-16s i32=%s tok=%s raw=%s" % (
                name[:16], i32s[:6], tok,
                raw.get(tok).hex(" ") if tok and raw.get(tok) else "-"))

    p("\n  锚点总数:", len(anchors))

    # 同名是否同 token；同 token 是否多名
    name2tok = defaultdict(set)
    tok2name = defaultdict(set)
    for a in anchors:
        if a["tok"]:
            name2tok[a["name"]].add(a["tok"])
            tok2name[a["tok"]].add(a["name"])
    multi_name = {t: v for t, v in tok2name.items() if len(v) > 1}
    p("  同名多 token 的名称数:", sum(1 for v in name2tok.values() if len(v) > 1))
    p("  同 token 多名的 token 数:", len(multi_name))
    for t, v in list(multi_name.items())[:5]:
        p("    ", t, "->", list(v)[:3])

    # ---- 3. 子目 token 与人材机 token 重合度 ----
    rc_set, zm_set = set(x.decode() for x in rc_toks), set(x.decode() for x in zm_toks)
    p("\n== token 空间重合 ==")
    p("  子目 token 能在人材机表中找到:", len(zm_set & rc_set), "/", len(zm_set))
    p("  仅子目出现:", len(zm_set - rc_set), " 仅人材机出现:", len(rc_set - zm_set))

    # ---- 4. 原始字节样例（去重前 20）----
    p("\n== token 原始字节样例（前 20 唯一）==")
    for t, r in list(raw.items())[:20]:
        p("  %-14s %s" % (t, r.hex(" ")))

    os.makedirs(OUT, exist_ok=True)
    out_path = os.path.join(OUT, "token_structure.txt")
    open(out_path, "w", encoding="utf-8").write(buf.getvalue())
    p("\nwritten:", out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
