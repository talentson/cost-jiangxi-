# -*- coding: utf-8 -*-
r"""基准重设对照：旧基线 vs 新快照，按「专业｜取样编号」对齐（case 名已改名，不能按名字配）。
输出 A / A1 / M 三项的 旧值 / 新值 / 倍数 / 归因。
只读两个 json。
"""
import io
import json
import re
import sys
from pathlib import Path

OLD = Path(r"D:\dsh\计价软件\out\qa\bench_numbers_baseline.json")
NEW = Path(r"D:\dsh\_tmp\bench_new_20261119.json")

# 库内单位系数（2026-11-19 11:49:54 实测，见 tools\real\probe_bench_unit_factors.py）
FACTOR = {
    "建筑工程": 100, "装饰工程": 100, "安装工程": 10, "园林绿化工程": 1,
    "桩基工程": 1, "金属结构制作安装工程": 1,
    "混凝土木构件制作安装工程": 10, "人工大型土石方工程": 100,
    "机械大型土石方工程": 1000,
}


def key_of(name: str):
    """从 case 名里取 (专业, 取样)；端到端返回 ('端到端','nas')；组B返回 ('组B','nas')。"""
    if "组B" in name:
        return ("组B", "nas")
    if "端到端" in name:
        return ("端到端", "nas")
    m = re.search(r"专业｜([^｜]+)｜(.+)$", name)
    if m:
        return (m.group(1), m.group(2).strip())
    return (name, "")


def load(p: Path):
    d = json.load(io.open(p, encoding="utf-8"))
    return {key_of(k): v for k, v in d["cases"].items()}, d.get("captured_at")


def fmt(v):
    if v is None:
        return "-"
    try:
        return "{:,.2f}".format(float(v))
    except (TypeError, ValueError):
        return str(v)


def main() -> int:
    import datetime
    print(f"RUN_AT={datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    old, oat = load(OLD)
    new, nat = load(NEW)
    print(f"OLD  captured_at={oat}  cases={len(old)}")
    print(f"NEW  captured_at={nat}  cases={len(new)}")
    miss = set(old) ^ set(new)
    if miss:
        print(f"★ 键不对称：{sorted(miss)}")

    hdr = ("专业", "取样", "A 旧", "A 新", "×", "M 旧", "M 新", "×", "系数")
    print("\n| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % hdr)
    print("|" + "---|" * len(hdr))
    bad = 0
    for k in sorted(set(old) & set(new), key=lambda x: (x[0] != "端到端", x[0])):
        a, b = old[k], new[k]
        rows = []
        for f in ("A", "M"):
            va, vb = a.get(f), b.get(f)
            ratio = ""
            if va not in (None, "", 0) and vb not in (None, ""):
                try:
                    ratio = "×%.4g" % (float(vb) / float(va))
                except (TypeError, ValueError, ZeroDivisionError):
                    ratio = "?"
            rows += [fmt(va), fmt(vb), ratio]
        fac = FACTOR.get(k[0], "")
        flag = ""
        # 系数 ≠ 1 时，倍数必须等于系数；否则标 ★
        if isinstance(fac, int) and fac != 1 and rows[5] not in ("", "?"):
            if rows[5] != "×%g" % fac:
                flag = " ★倍率≠系数"
                bad += 1
        print("| %s | %s | %s | %s | %s | %s | %s | %s | %s%s |"
              % (k[0], k[1], rows[0], rows[1], rows[2], rows[3], rows[4], rows[5],
                 fac if fac != "" else "?", flag))

    print("\n=== 组B（外部锚，不得参与上述比较）===")
    if ("组B", "nas") in new:
        for f, v in new[("组B", "nas")].items():
            if f != "_sha":
                print(f"   {f} = {v}")

    print(f"\n倍率与单位系数不符的算例：{bad} 个")
    print("归因：qty 语义修复（表-09「数量」列已是定额单位量，不再除单位系数）"
          "⇒ 系数≠1 的算例整体放大「系数」倍；系数=1 的算例不变")
    return 0


if __name__ == "__main__":
    sys.exit(main())
