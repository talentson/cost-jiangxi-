# -*- coding: utf-8 -*-
"""报表出件链的**最小依赖闭包**（静态 import 扫描，不靠记忆列举）。

为什么要有这个脚本（2026-11-16）：发布包按「逐个文件加白名单」打包，漏了 `proj_summary.py`，
于是包内 `gen_reports` / `gen_settle_reports` **模块级 import 即失败**，而 67 项门禁全绿
（报表这条路在包内从没被 import 过）。白名单必然漏，正确做法是整目录带走；
但"整目录带走"也要能证明**没有缺项**——本脚本给的就是这份可核对的闭包。

做法：
  ① 入口＝我这一域的所有出件/门禁脚本（ENTRY）；
  ② 用 ast 抽 import（顶层包名），只在 tools\\ 与工作区里**解析得到的本地模块**上做 BFS；
  ③ 其余归「外部依赖」，并区分标准库与第三方（靠 sys.stdlib_module_names）；
  ④ 顺带扫代码常量里引用的非 .py 资源（模板目录、只读库），单列。

输出：控制台摘要 + `tools\\reports\\template\\报表出件最小依赖闭包.md`（给打包方核对）。

退出码：0=闭包可算且全部本地模块存在；1=有本地模块解析不到（说明清单本身不全）；2=用法错误。
"""
from __future__ import annotations

import ast
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
OUT_MD = os.path.join(HERE, "template", "报表出件最小依赖闭包.md")

# 我这一域的入口（出件 + 门禁 + 判据）；新增入口要加到这里，否则闭包会漏
ENTRY = [
    "gen_caliber_reports.py",      # 双口径 20 份件 + 4 套审核文书
    "gen_reports.py",              # 单口径件（fill_05 侧）
    "gen_settle_reports.py",       # 结算/审核报表
    "gen_material_diff.py",        # 真实材料价差件（表-05 真实路径）
    "gen_edit_diff.py",            # 表-14 台账（唯一实现）
    "make_templates.py",           # 双口径模板
    "make_std_templates.py",       # 国标表样模板
    "make_report_book.py",         # 装订成一本
    "verify_templates.py",         # 模板门禁
    "verify_caliber.py",           # 双口径门禁
    "verify_layout.py",            # 版面门禁
    "verify_reports.py",           # P4 门禁
    "chk_amount_dims.py",          # 金额量纲判据
    "chk_t09_reconcile.py",        # 表-09 对账
    "chk_t05_columns.py",          # 表-05 列宽
    "chk_caliber_freshness.py",    # 出件新鲜度（只适用于源码树）
    "proj_summary.py",             # 汇总行唯一实现
    "caliber_profile.py",          # 口径包/表头/抬头
    "fill_t05_header.py",          # 表-05 抬头填数（唯一实现）
    "std_tables.py",               # 国标表样规格库
    "std_rules.py",
]
# 解析本地模块时按顺序搜索的目录（相对工作区）
SEARCH = ["tools/reports", "tools/engine", "tools/libreoffice",
          "tools/interface", "tools/import_", "tools/qa", "tools"]


def _top(name):
    return (name or "").split(".")[0]


def _imports(path):
    """抽一个 .py 的顶层 import 名（含函数体内的延迟 import——填数器/台账都是那种写法）。"""
    try:
        tree = ast.parse(open(path, encoding="utf-8").read())
    except Exception:                                          # noqa: BLE001
        return set()
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                out.add(_top(a.name))
        elif isinstance(node, ast.ImportFrom):
            if node.level:            # 相对 import 在本项目里不用
                continue
            out.add(_top(node.module))
    return {x for x in out if x}


_DYN_RE = re.compile(r'spec_from_file_location\(\s*["\']([^"\']+)["\']\s*,\s*'
                     r'os\.path\.join\([^)]*?["\']([\w.\-]+\.py)["\']')


def _dynamic(path):
    """动态加载（importlib.util.spec_from_file_location）抓不到 ast.Import，
    但它是硬依赖——2026-11-16 实测：`lo_uno` 就是这么进来的，静态扫描整份漏掉它。
    返回 (模块别名, 文件名)。"""
    try:
        txt = open(path, encoding="utf-8").read()
    except Exception:                                          # noqa: BLE001
        return []
    return [(m.group(1), m.group(2)) for m in _DYN_RE.finditer(txt)]


DYNAMIC_FILES = {}


def _find_by_filename(fname):
    for d in SEARCH:
        p = os.path.join(WS, d, fname)
        if os.path.exists(p):
            return p
    return None


def _local_file(mod):
    for d in SEARCH:
        p = os.path.join(WS, d, mod + ".py")
        if os.path.exists(p):
            return p
    p = os.path.join(WS, mod + ".py")
    return p if os.path.exists(p) else None


def build():
    local, unresolved, external = {}, [], set()
    todo = []
    for e in ENTRY:
        p = os.path.join(HERE, e)
        if not os.path.exists(p):
            unresolved.append(e)
            continue
        todo.append((e[:-3], p))
    while todo:
        mod, path = todo.pop()
        if mod in local:
            continue
        local[mod] = path
        for alias, fname in _dynamic(path):
            if fname in DYNAMIC_FILES:
                continue
            has_file = _find_by_filename(fname)
            if has_file:
                DYNAMIC_FILES[fname] = has_file
            else:
                unresolved.append("%s（动态加载，找不到文件）" % fname)
        for dep in _imports(path):
            if dep in local:
                continue
            f = _local_file(dep)
            if f:
                todo.append((dep, f))
            elif dep in sys.stdlib_module_names:
                external.add(("标准库", dep))
            else:
                external.add(("第三方/LO", dep))
    return local, unresolved, external


def _resources():
    """非 .py 资源：模板目录与只读库（代码常量里出现即算）。"""
    hits = []
    for name in ("template", "out\\信息价", "info_price.sqlite", "gld.sqlite",
                 "sjms_quota.sqlite", "project.db"):
        for mod, path in build()[0].items():
            try:
                txt = open(path, encoding="utf-8").read()
            except Exception:                                  # noqa: BLE001
                continue
            if name in txt:
                hits.append((name, mod))
    seen, out = set(), []
    for n, m in hits:
        if n not in seen:
            seen.add(n)
            out.append((n, m))
    return out


def main():
    local, unresolved, external = build()
    std = sorted(d for k, d in external if k == "标准库")
    third = sorted(d for k, d in external if k != "标准库")

    print("报表出件链依赖闭包（静态扫描，%d 个入口）" % len(ENTRY))
    print("  动态加载 %d 个：%s" % (len(DYNAMIC_FILES), "、".join(sorted(DYNAMIC_FILES)) or "无"))
    print("  本地模块 %d 个 ｜ 标准库 %d 个 ｜ 第三方/LO %d 个 ｜ 解析不到 %d 个"
          % (len(local), len(std), len(third), len(unresolved)))
    print("  本地：" + "、".join(sorted(local)))
    print("  第三方/LO：" + ("、".join(third) if third else "无"))
    if unresolved:
        print("  !! 解析不到：" + "、".join(unresolved))

    lines = ["# 报表出件链最小依赖闭包（`tools\\reports` 整目录带走的核对清单）", "",
             "> 由 `tools\\reports\\chk_report_closure.py` 静态扫描生成，**不要手改**；",
             "> 改完代码重跑本脚本，清单会自己跟着变。生成目的：2026-11-16 发布包",
             "> 按白名单打包漏了 `proj_summary.py`，包内 `gen_reports` / `gen_settle_reports`",
             "> 模块级 import 即失败，而 67 项门禁全绿（报表这条路在包内从没被 import 过）。",
             "", "## 一、本地模块（必须在包内，%d 个）" % len(local), "",
             "| 模块 | 文件 |", "|---|---|"]
    for mod in sorted(local):
        lines.append("| `%s` | `%s` |" % (mod, os.path.relpath(local[mod], WS).replace("\\", "/")))
    if DYNAMIC_FILES:
        lines += ["", "### 动态加载（`spec_from_file_location`，静态 import 抓不到）", ""]
        for f, pth in sorted(DYNAMIC_FILES.items()):
            lines.append("- `%s` → `%s`" % (f, os.path.relpath(pth, WS).replace("\\", "/")))
    lines += ["", "## 二、外部依赖", "",
              "- 标准库：%s" % ("、".join(std) if std else "无"),
              "- 第三方 / LibreOffice：%s" % ("、".join(third) if third else "无"),
              "", "## 三、非 .py 资源（按需带，不是代码闭包）", ""]
    for n, m in _resources():
        lines.append("- `%s`（首次出现在 `%s`）" % (n, m))
    lines += ["", "## 四、核对方式（打包方用）", "",
              "```powershell",
              "$ws = (Get-ChildItem D:\\dsh\\计价软件\\tools\\reports\\*.py | Measure-Object).Count",
              "$pk = (Get-ChildItem D:\\dsh\\计价软件\\release\\tools\\reports\\*.py | Measure-Object).Count",
              "Write-Output \"工作区 $ws ｜ 包内 $pk\"    # 两个数相等即无缺项",
              "```", "",
              "更硬的判据是包内 import 冒烟（`LO_REEXEC=1` 先设）：",
              "`gen_reports` / `gen_settle_reports` / `gen_caliber_reports` / `caliber_profile`",
              "任一 `ImportError` 即 FAIL。**文件数相等只证明没漏，import 成功才证明能起来。**", ""]
    os.makedirs(os.path.dirname(OUT_MD), exist_ok=True)
    open(OUT_MD, "w", encoding="utf-8").write("\n".join(lines))
    print("  清单已写：%s" % OUT_MD)
    return 1 if unresolved else 0


if __name__ == "__main__":
    sys.exit(main())
