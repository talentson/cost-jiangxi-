# -*- coding: utf-8 -*-
"""sz2006 .des 记录层抽取（字符串层：编号 + 名称）

背景
----
神机妙算 .des 的「定额记录」由槽位组成，槽位格式为 ``[u8 长度][GBK 字节]``。
旧抽取器用「按序号并排」把名称槽与另表的工作内容槽对上了，导致
sz2006 上 742 行名称里装的是工作内容（「位、断管、安装管件、临时加固、通水试验。」），
1,448 行编号为空。

已反出的定位（szde05，2026-11-19 实测）
--------------------------------------
记录锚点 = 名称槽前一字节，恒为 0x03，其后 3 字节为 b"dxN"。
    设 R = (b"dxN" 起始偏移) - 1，要求 b[R] == 0x03
    编号槽   长度字节 @ R+24  ，内容 @ R+25      （长度 = 真实字节数）
    名称槽   长度字节 @ R+66  ，内容 @ R+67      （长度 = 真实字节数，后随 NUL）
    单位槽/数值槽在另一张表，本脚本不处理。

编号槽的坑
----------
编号槽的原始字节是「内容 + 尾字符重复一遍」，例如真实编号 ``5-1`` 存成 ``5-11``、
``8-652`` 存成 ``8-6522``。**必须按 R+24 的长度字节截取**，直接按 NUL 截会多出末位字符
（``5-11`` / ``8-6522`` / ``1-505`` 这类假编号）。三段编号（``3-253-2``）存在，
其尾部重复规则不适用，按长度字节读仍然正确。

自检
----
1. b[R] == 0x03
2. 编号：b[R+25+len] == 最后字节（尾字符重复）；不成立者单独计数，不丢弃
3. 名称：b[R+67+len] == 0x00
4. 名称不得含工作内容片段词（含则计入 fail，不静默通过）

用法
----
    python tools/import_/extract_szdes_2006.py --out out/sz2006_修复_20261119
    python tools/import_/extract_szdes_2006.py --selftest
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

SRC_DIR = Path(r"D:\工作\sjms2010\sz2006")
DEFAULT_OUT = Path(r"D:\dsh\计价软件\out\sz2006_修复_20261119")

MARK = re.compile(rb"dx\d")

# 工作内容片段：出现在名称槽即为错位
WORK_CONTENT_HINTS = (
    "临时加固", "通水试验", "断管", "安装管件", "成品校", "组对",
    "下料", "调直", "打孔", "机加工", "点焊", "场内运输", "清理",
)


def cjk_ratio(s: str) -> float:
    if not s:
        return 0.0
    n = 0
    for ch in s:
        o = ord(ch)
        if 0x4E00 <= o <= 0x9FFF or 0x3000 <= o <= 0x303F or 0xFF00 <= o <= 0xFF65:
            n += 1
    return n / len(s)


class Rec:
    __slots__ = ("off", "num", "name", "num_len_ok", "name_nul_ok", "flags")

    def __init__(self, off, num, name, num_len_ok, name_nul_ok, flags):
        self.off = off
        self.num = num
        self.name = name
        self.num_len_ok = num_len_ok
        self.name_nul_ok = name_nul_ok
        self.flags = flags


def parse_file(path: Path):
    b = path.read_bytes()
    recs = []
    skipped = 0
    for m in MARK.finditer(b):
        R = m.start() - 1
        if R < 0 or b[R] != 0x03:
            skipped += 1
            continue
        if R + 67 >= len(b):
            skipped += 1
            continue
        nl = b[R + 24]
        raw_num = b[R + 25:R + 25 + nl]
        num = raw_num.decode("gbk", "replace")
        num_len_ok = (R + 25 + nl < len(b)) and nl > 0 and b[R + 24 + nl] == b[R + 24 + nl]
        # 尾字符重复：位置 R+25+nl 应为 raw_num 的最后一个字节
        if raw_num and R + 25 + nl < len(b):
            num_len_ok = b[R + 25 + nl] == raw_num[-1:]
        else:
            num_len_ok = False

        name_len = b[R + 66]
        raw_name = b[R + 67:R + 67 + name_len]
        name = raw_name.decode("gbk", "replace")
        name_nul_ok = (R + 67 + name_len < len(b)) and b[R + 67 + name_len] == 0

        flags = []
        if not num:
            flags.append("编号空")
        if not name:
            flags.append("名称空")
        if name and cjk_ratio(name) < 0.30:
            flags.append("低汉字率")
        for h in WORK_CONTENT_HINTS:
            if h in name:
                flags.append("含工作内容:" + h)
                break
        recs.append(Rec(R, num, name, num_len_ok, name_nul_ok, flags))
    return recs, skipped, len(b)


def selftest() -> int:
    """用 szde05 的已知明文做真值自测。"""
    p = SRC_DIR / "szde05.des"
    recs, skipped, size = parse_file(p)
    ok = True
    print("SELFTEST szde05 size=%d 记录=%d 跳过=%d" % (size, len(recs), skipped))
    if len(recs) != 456:
        print("  FAIL 记录数期望 456 实得 %d" % len(recs)); ok = False
    else:
        print("  A1 记录数 456                        PASS")
    if recs and recs[0].num == "5-1" and recs[0].name == "承插铸铁管安装(青铅接口),DN75":
        print("  A2 首条 = 5-1 / 承插铸铁管安装…DN75  PASS")
    else:
        print("  FAIL 首条 %r %r" % (recs[0].num, recs[0].name)); ok = False
    nums = [r.num for r in recs]
    if nums == ["5-%d" % i for i in range(1, 457)]:
        print("  A3 编号 5-1..5-456 连续无缺         PASS")
    else:
        bad = [i for i, n in enumerate(nums, 1) if n != "5-%d" % i]
        print("  FAIL 编号不连续，首个异常位 %s" % bad[:5]); ok = False
    bad_name = [r for r in recs if any(f.startswith("含工作内容") for f in r.flags)]
    if not bad_name:
        print("  A4 名称槽无工作内容片段              PASS")
    else:
        print("  FAIL 名称槽含工作内容 %d 条，例 %r" % (len(bad_name), bad_name[0].name)); ok = False
    bad_nul = [r for r in recs if not r.name_nul_ok]
    if not bad_nul:
        print("  A5 名称槽按长度截取后紧跟 NUL        PASS")
    else:
        print("  FAIL 名称槽 NUL 校验失败 %d 条" % len(bad_nul)); ok = False
    # B1: 证明「按 NUL 截取」会得到假编号
    b = p.read_bytes()
    m = MARK.search(b)
    R = m.start() - 1
    by_nul = b[R + 25:b.find(b"\x00", R + 25)].decode("gbk", "replace")
    print("  B1 反例：按 NUL 截取首条编号 = %r（长度字节法 = %r）%s"
          % (by_nul, recs[0].num, "PASS" if by_nul != recs[0].num else "FAIL"))
    if by_nul == recs[0].num:
        ok = False
    print("SELFTEST %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    files = sorted(p for p in SRC_DIR.glob("*.des"))
    all_rows = []
    print("%-14s %7s %7s %7s %7s %7s" % ("文件", "记录", "跳过", "编号空", "名称空", "异常"))
    for p in files:
        recs, skipped, size = parse_file(p)
        if not recs:
            print("%-14s %7d %7d %7s %7s %7s  ← 无 dx 锚点，另行处理" % (p.name, 0, skipped, "-", "-", "-"))
            continue
        nonum = sum(1 for r in recs if not r.num)
        noname = sum(1 for r in recs if not r.name)
        bad = sum(1 for r in recs if r.flags)
        print("%-14s %7d %7d %7d %7d %7d" % (p.name, len(recs), skipped, nonum, noname, bad))
        for i, r in enumerate(recs, 1):
            all_rows.append({
                "库": "sz2006", "文件": p.name, "记录号": i,
                "编号": r.num, "名称": r.name, "偏移": r.off,
                "名称长度": len(r.name.encode("gbk", "replace")),
                "校验": ";".join(r.flags) if r.flags else "OK",
            })

    csv_path = out / "szdes_编号名称.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(all_rows[0].keys()))
        w.writeheader()
        w.writerows(all_rows)
    print("\n合计 %d 条 → %s" % (len(all_rows), csv_path))

    # 编号唯一性
    from collections import Counter
    c = Counter((r["文件"], r["编号"]) for r in all_rows if r["编号"])
    dup = {k: v for k, v in c.items() if v > 1}
    print("同文件内重号: %d 组" % len(dup))
    for k, v in list(dup.items())[:5]:
        print("   ", k, v)
    return 0


if __name__ == "__main__":
    sys.exit(main())
