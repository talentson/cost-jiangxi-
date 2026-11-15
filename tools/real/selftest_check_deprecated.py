# -*- coding: utf-8 -*-
r"""作废值扫描器自测：把四个已踩过的坑各钉一条。

坑 1  词表过宽：17.5213% 被 17\.56?\d*% 当成 17.6%（信息价真实费率，不是旧口径）
坑 2  无边界：2.13 / 7410.25 里的 "13 / 74" 被认成旧口径
坑 3  归档正则：写 qa\\ 而路径已转成 /，对 out/qa 永不生效
坑 4  自引用：门禁自身/打包脚本里的 bad_tokens 字面量表被当成残留
反向（必须仍红）：真残留不能被任何一条放行规则洗白。

运行：python tools\real\selftest_check_deprecated.py
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_deprecated_values import scan  # noqa: E402

CASES = [
    # (名称, 相对路径, 内容行, 期望：True=判残留 / False=判合规)
    ("坑1 信息价真实费率 17.5213%", "out/信息价/csv/t.csv",
     "2026-06-05,防火涂料,木质面,kg,九江,15,17.5213%,源.pdf", False),
    ("坑1 旧值 17.6% 无保护语", "out/report/x.md",
     "- 影响面：汇总区 13/74 = 17.6% 不受影响", True),
    ("坑2 价格串 2.13 / 7410.25", "out/sjms/t.csv",
     'sz2006,des,3-374,"陆上安装T型梁",m3,2273.14,2,2273.12,-0.02,通过,23.5×2.13 / 7410.25×0.3', False),
    ("坑2 真旧口径 13/74 单独出现", "out/交付/t.md",
     "命中率 13/74 写进对外示例", True),
    ("坑3 out/qa 下的产物应判合规", "out/qa/_auto_entry/out/t.json",
     '"PROVINCE_全省": "124785.20"', False),
    ("坑3 非 qa 目录同一行仍判残留", "out/交付/t2.json",
     '"PROVINCE_全省": "124785.20"', True),
    ("坑4 打包脚本词表字面量", "tools/make_release.py",
     'bad_tokens = ("13/74", "17.6%", "124,785.20")', False),
    ("坑4 门禁自身 DEPRECATED 表", "tools/real/check_deprecated_values.py",
     '    r"(?<![\\d.])13\\s*/\\s*74(?!\\d)": ("表-05 命中率旧口径", r"(9/74)"),', False),
    ("反向 保护性表述仍合规", "out/交付/t3.md",
     "撤前 124,785.20，仅作历史对照", False),
    ("反向 新旧并列仍合规", "out/交付/t4.md",
     "| 命中 | 13/74 | **9/74 = 12.162%** |", False),
    ("反向 裸旧值必须红", "out/交付/t5.md",
     "全省参考价差 124,785.20 元", True),
]


def main():
    ok = bad = 0
    for name, rel, line, expect_hit in CASES:
        BASE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "_scanfixture")
        os.makedirs(BASE, exist_ok=True)
        d = tempfile.mkdtemp(prefix="dep_", dir=BASE)
        fp = os.path.join(d, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "w", encoding="utf-8") as fh:
            fh.write(line + "\n")
        # 直接对临时根扫，屏蔽工作区其它文件
        hits, arch = scan([d])
        got = len(hits) > 0
        good = (got == expect_hit)
        ok, bad = (ok + 1, bad) if good else (ok, bad + 1)
        print("  %s %-34s 期望=%-4s 实得=%-4s %s"
              % ("PASS" if good else "FAIL", name,
                 "残留" if expect_hit else "合规", "残留" if got else "合规",
                 "" if good else "← %d hit / %d arch" % (len(hits), len(arch))))
    print("DEPRECATED_SELFTEST=%s %d/%d" % ("PASS" if bad == 0 else "FAIL", ok, ok + bad))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
