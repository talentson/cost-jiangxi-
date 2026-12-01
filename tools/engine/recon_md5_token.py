# -*- coding: utf-8 -*-
"""验证 token 是否为 MD5/SHA1 截断（只读）。

GNDBEngine64.dll 导入了 getMD5 与 SHA1HashStream，但前几轮哈希穷举只做过
CRC64/FNV/Murmur/xxHash，从未测 MD5/SHA1 截断。本脚本用 4,077 条锚点
（编号 8 位数字 <-> token 8 字节）做全变体统计判定。
输出 _recon/md5_token.txt
"""
from __future__ import annotations

import base64
import hashlib
import io
import os
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

IDX = (r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库"
       r"\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据\人材机索引.Index")
OUT = r"D:\dsh\计价软件\_recon"


def parse_index():
    d = open(IDX, "rb").read()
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
            raw = base64.b64decode(tok)
        except Exception:
            break
        if len(raw) == 8:
            rows.append((rid & 0xFFFFFFFF, code, name, raw))
    return rows


def slices(dg: bytes):
    return {
        "[:8]": dg[:8],
        "[4:12]": dg[4:12],
        "[8:16]": dg[8:16],
        "[-8:]": dg[-8:],
        "[:8]_rev": dg[:8][::-1],
        "[-8:]_rev": dg[-8:][::-1],
    }


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    rows = parse_index()
    p("锚点 %d 条" % len(rows))
    r0 = rows[0]
    p("首条 id=%d code=%s name=%s tok=%s\n"
      % (r0[0], r0[1].decode("ascii", "replace"),
         r0[2].decode("gbk", "replace"), r0[3].hex(" ")))

    def plains(rid, code, name):
        c = code
        nm_gbk = name
        nm_utf8 = name.decode("gbk", "replace").encode("utf-8")
        out = {
            "code": c,
            "code+name_gbk": c + nm_gbk,
            "name_gbk": nm_gbk,
            "name_utf8": nm_utf8,
            "id_ascii": str(rid).encode(),
            "id_le64": struct.pack("<q", rid),
            "id_be64": struct.pack(">q", rid),
            "id_le32": struct.pack("<i", rid),
        }
        return out

    algos = {
        "md5": lambda x: hashlib.md5(x).digest(),
        "sha1": lambda x: hashlib.sha1(x).digest(),
        "sha256": lambda x: hashlib.sha256(x).digest(),
    }

    results = []
    p("== 变体扫描（前 40 条锚点先快速筛）==")
    sample = rows[:40]
    for an, af in algos.items():
        for pn in ["code", "code+name_gbk", "name_gbk", "name_utf8", "id_ascii",
                   "id_le64", "id_be64", "id_le32"]:
            for sn in ["[:8]", "[4:12]", "[8:16]", "[-8:]", "[:8]_rev", "[-8:]_rev"]:
                ok = 0
                for rid, code, name, raw in sample:
                    pt = plains(rid, code, name)[pn]
                    if af(pt).hex() and sn in slices(af(pt)) and \
                            slices(af(pt))[sn] == raw:
                        ok += 1
                if ok:
                    results.append((an, pn, sn, ok))

    if results:
        p("\n!! 前 40 条中有命中：")
        for an, pn, sn, ok in results:
            p("   %s(%s)%s  命中 %d/40" % (an, pn, sn, ok))

        p("\n== 全量验证 ===")
        for an, pn, sn, _ in results:
            ok = 0
            for rid, code, name, raw in rows:
                pt = plains(rid, code, name)[pn]
                if slices(algos[an](pt))[sn] == raw:
                    ok += 1
            p("   %s(%s)%s  %d / %d" % (an, pn, sn, ok, len(rows)))
    else:
        p("\n前 40 条锚点对 %d 个哈希变体全部 0 命中。"
          % (len(algos) * 8 * 6))
        p("结论：token 不是 MD5/SHA1/SHA256 对 编号/名称/ID 的直接截断。")

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "md5_token.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
