# -*- coding: utf-8 -*-
"""定额库「逐库 + 逐文件」内容指纹（2026-11-19）。

为什么要在修之前拍：
  Chief 给数据侧的第 ⑥ 条判据是「只验 sz2006 变对不够，还得证明
  tj2005/zs2005/az2005/yl2006 一行没动」。这句话只有**修之前**拍了指纹才证得了；
  修完再拍，就没有对照物。

做法：
  · 逐库：把该库全部行按编号排序，取 9 个字段拼成规范串 → sha256；另记行数
  · 逐文件：按 (库, 文件) 分组同样处理，并单独列出 szde01/02/09 三个对照基准
  · 只用 mode=ro，不改库

用法：
  python tools\\qa\\qa_quota_lib_fingerprint.py            拍当前指纹
  python tools\\qa\\qa_quota_lib_fingerprint.py --diff A B  比两份指纹
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import sqlite3
import sys
from datetime import datetime

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DB = os.path.join(WS, "out", "sjms_quota.sqlite")
QA = os.path.join(WS, "out", "qa")
FIELDS = ("编号", "名称", "单位", "单位系数", "基价", "人工费", "材料费", "机械费", "其他")


def norm(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        return ("%.6f" % v).rstrip("0").rstrip(".")
    return str(v).strip()


def sig(rows) -> tuple:
    h = hashlib.sha256()
    for r in rows:
        h.update(("|".join(norm(r[f]) for f in FIELDS) + "\n").encode("utf-8"))
    return len(rows), h.hexdigest()


def main() -> int:
    if len(sys.argv) > 2 and sys.argv[1] == "--diff":
        return diff(sys.argv[2], sys.argv[3])
    if not os.path.exists(DB):
        print("ENV_INCOMPLETE 缺 %s" % DB)
        return 2
    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            "select 库,文件,编号,名称,单位,单位系数,基价,人工费,材料费,机械费,其他 from quota"
        ).fetchall()
    finally:
        con.close()
    print("RUN_AT %s ｜ 全库 %d 行" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), len(rows)))

    by_lib, by_file = {}, {}
    for r in rows:
        by_lib.setdefault(r["库"], []).append(r)
        by_file.setdefault((r["库"], (r["文件"] or "")), []).append(r)

    out = {"run_at": datetime.now().isoformat(timespec="seconds"),
           "db": os.path.relpath(DB, WS), "total_rows": len(rows),
           "fields": list(FIELDS), "libraries": {}, "files": {}}
    print()
    print("%-10s %8s %s" % ("库", "行数", "sha256(前 16)"))
    print("-" * 46)
    for lib in sorted(by_lib):
        n, h = sig(by_lib[lib])
        out["libraries"][lib] = {"rows": n, "sha256": h}
        print("%-10s %8d %s" % (lib, n, h[:16]))
    for (lib, fn) in sorted(by_file):
        n, h = sig(by_file[(lib, fn)])
        out["files"]["%s\t%s" % (lib, fn)] = {"rows": n, "sha256": h}

    # szde01/02/09 —— 修复后的对照基准
    print()
    print("== szde01 / szde02 / szde09（判据③ 的对照基准：修完必须一字不变）==")
    for (lib, fn) in sorted(by_file):
        if lib == "sz2006" and any(k in fn for k in ("szde01", "szde02", "szde09")):
            n, h = sig(by_file[(lib, fn)])
            print("   %-34s 行=%-5d %s" % (fn, n, h[:16]))

    path = os.path.join(QA, "quota_fingerprint_%s.json" % datetime.now().strftime("%Y%m%d_%H%M%S"))
    with io.open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print()
    print("产物 %s" % os.path.basename(path))
    print("修完之后跑： python tools\\qa\\qa_quota_lib_fingerprint.py --diff <本份> 或直接拍新的一份再比")
    return 0


def diff(a: str, b: str) -> int:
    """比两份指纹：逐库、逐文件列出 变动/新增/消失。"""
    A = json.load(io.open(a, encoding="utf-8"))
    B = json.load(io.open(b, encoding="utf-8"))
    print("A %s（%s，%d 行）" % (os.path.basename(a), A["run_at"], A["total_rows"]))
    print("B %s（%s，%d 行）" % (os.path.basename(b), B["run_at"], B["total_rows"]))
    print()
    print("== 逐库 ==")
    changed = []
    for lib in sorted(set(A["libraries"]) | set(B["libraries"])):
        x, y = A["libraries"].get(lib), B["libraries"].get(lib)
        if x == y:
            print("   %-10s 未变（%s 行）" % (lib, x["rows"] if x else "—"))
        else:
            changed.append(lib)
            print("   %-10s **变了**：%s 行/%s → %s 行/%s"
                  % (lib,
                     x["rows"] if x else "—", (x["sha256"][:12] if x else "—"),
                     y["rows"] if y else "—", (y["sha256"][:12] if y else "—")))
    print()
    print("== 逐文件（只列变动）==")
    fc = 0
    for k in sorted(set(A["files"]) | set(B["files"])):
        if A["files"].get(k) != B["files"].get(k):
            fc += 1
            x, y = A["files"].get(k), B["files"].get(k)
            print("   %-40s %s → %s" % (k.replace("\t", " / "),
                                        "%s 行" % x["rows"] if x else "（无）",
                                        "%s 行" % y["rows"] if y else "（无）"))
    print()
    untouched = [l for l in ("tj2005", "zs2005", "az2005", "yl2006")
                 if l not in changed and l in A["libraries"]]
    print("其他四库未变：%s（%s）" % (bool(len(untouched) == 4) and not (set(untouched) & set(changed)),
                                    "、".join(untouched) or "无"))
    print("变动库：%s ｜ 变动文件数：%d" % ("、".join(changed) or "无", fc))
    return 0 if unchanged_ok(changed) else 1


def unchanged_ok(changed) -> bool:
    """修 sz2006 时，只允许 sz2006 变。"""
    return set(changed) <= {"sz2006"}


if __name__ == "__main__":
    raise SystemExit(main())
