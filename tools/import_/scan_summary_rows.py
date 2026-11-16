# -*- coding: utf-8 -*-
"""全库 `project_summary` 行完整性盘点（939 个 project.db）。

回答：**哪些工程能出总造价、哪些只能到分部分项。**

关键口径（本次盘点最重要的发现）：
  `其中：定额人工费` 在同一库里出现**两次**——一次在分部分项段、一次在单价措施段。
  只按标签子串匹配会抓到分部分项那条，把「分部分项人工费」当成「单价措施人工费」，
  于是「能出总造价」的库数会被虚增。**必须按行序归属**（本脚本 by_position）。

  「行在但金额 NULL」按缺源计，不当 0。
  可出总造价 = A 有值 且 B/B1/O 三行齐全有值（C/I/K 由基数派生，不要求汇总行）。

只读；`Path.as_uri()` 打开（手拼 file: 会把 # 当 fragment）。
产物：out\\qa\\汇总行完整性盘点.md
"""
import os
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8")

OUT = os.path.join(WS, "out", "qa", "汇总行完整性盘点.md")
KEYS = ("A", "B", "B1", "O", "C", "I", "K")
DESC = {"A": "分部分项工程费", "B": "单价措施项目清单计价合计", "B1": "单价措施人工费",
        "O": "其他项目清单计价合计", "C": "总价措施项目清单计价合计",
        "I": "规费", "K": "税金"}


def find_dbs():
    for dp, dns, fns in os.walk(os.path.join(WS, "out")):
        dns[:] = [d for d in dns if d not in ("_变体", "__pycache__", "pytest-of-admin")]
        if "project.db" in fns:
            yield os.path.join(dp, "project.db")


def kind_of(rel):
    """库的性质——**每个数都必须能回答「范围是什么」**（Chief 2026-11-16 定的规矩）。

    real    真实工程（out/projects/real 下，源自真实导出件）
    fixture 合成夹具（out/_验收 下，我们自己造的）
    demo    演示/日常运行产物（out/demo_*、demo_run_*）
    other   其余（临时、试验）
    """
    r = rel.replace("\\", "/")
    if "/projects/real/" in r or r.startswith("out/projects/real/"):
        return "real"
    if "/_验收/" in r:
        return "fixture"
    if r.startswith("out/demo_") or "/demo_run_" in r:
        return "demo"
    return "other"


def read_rows(p):
    """返回 (rows[(id,label,amount)], has_table, err)。"""
    try:
        con = sqlite3.connect(Path(p).as_uri() + "?mode=ro", uri=True)
    except Exception as e:
        return [], False, "%s: %s" % (type(e).__name__, e)
    try:
        if not con.execute("select 1 from sqlite_master where type='table' "
                           "and name='project_summary'").fetchone():
            return [], False, None
        return list(con.execute("select id, label, amount from project_summary order by id")), \
            True, None
    except Exception as e:
        return [], True, "%s: %s" % (type(e).__name__, e)
    finally:
        con.close()


def by_position(rows):
    """按行序归属。只认「单价措施段」里的 `其中：定额人工费` 为 B1。"""
    out, sec = {}, "分部"
    for _i, lbl, amt in rows:
        s = str(lbl).strip()
        if "分部分项工程量清单计价合计" in s or s.startswith("分部分项"):
            sec = "分部"
            out.setdefault("A", (s, amt))
        elif s == "措施项目合计":
            sec = "措施"
        elif "单价措施项目清单计价合计" in s:
            sec = "措施-单价"
            out.setdefault("B", (s, amt))
        elif "总价措施项目清单计价合计" in s:
            sec = "措施-总价"
            out.setdefault("C", (s, amt))
        elif "其他项目清单计价合计" in s:
            sec = "其他"
            out.setdefault("O", (s, amt))
        elif s == "规费":
            out.setdefault("I", (s, amt))
        elif s == "税金":
            out.setdefault("K", (s, amt))
        elif s in ("单价措施人工费", "单价措施人工"):
            # 夹具/引擎写法：标签自明，不看段
            out.setdefault("B1", (s, amt))
        elif s == "其中：定额人工费":
            # 真实导出件写法：同名两处，只有「单价措施」段里那条才是 B1
            if sec == "措施-单价":
                out.setdefault("B1", (s, amt))
    return out


def by_label(rows):
    """只按标签匹配（旧的、会误取的那一版）——保留作对照，说明差异从哪来。"""
    lab = {}
    for _i, lbl, amt in rows:
        lab[str(lbl).strip()] = amt          # 同名后者覆盖前者
    rules = {"A": ("分部分项工程量清单计价合计", "分部分项工程费"),
             "B": ("单价措施项目清单计价合计",), "B1": ("单价措施人工费", "其中：定额人工费"),
             "O": ("其他项目清单计价合计",), "C": ("总价措施项目清单计价合计",),
             "I": ("规费",), "K": ("税金",)}
    out = {}
    for k, cands in rules.items():
        for lbl, amt in lab.items():
            if any(c in lbl for c in cands):
                out[k] = (lbl, amt)
                break
    return out


def main():
    per, errs, vocab = [], [], Counter()
    for p in find_dbs():
        rel = os.path.relpath(p, WS).replace("\\", "/")
        rows, has_tbl, err = read_rows(p)
        if err:
            errs.append((rel, err))
            continue
        for _i, lbl, _a in rows:
            vocab[str(lbl).strip()] += 1
        pos, labm = by_position(rows), by_label(rows)
        per.append({"db": rel, "kind": kind_of(rel), "has_table": has_tbl, "n": len(rows),
                    "pos": {k: (pos.get(k) or (None, None))[1] for k in KEYS},
                    "lab": {k: (labm.get(k) or (None, None))[1] for k in KEYS}})

    def tier(d, which):
        if not d["has_table"]:
            return "无汇总表"
        h = d[which]
        if h["A"] is not None and all(h[k] is not None for k in ("B", "B1", "O")):
            return "可出总造价"
        if h["A"] is not None:
            return "只能到分部分项"
        return "连分部分项也无源"

    cp = Counter(tier(d, "pos") for d in per)
    cl = Counter(tier(d, "lab") for d in per)
    miss = defaultdict(Counter)
    for d in per:
        t = tier(d, "pos")
        for k in ("B", "B1", "O"):
            if d["pos"][k] is None:
                miss[t][k] += 1

    L = ["# 全库 `project_summary` 行完整性盘点", "",
         "> `tools\\import_\\scan_summary_rows.py` 生成；只读、`Path.as_uri()` 打开。",
         "> 「行在但金额 NULL」按**缺源**计，不当 0。",
         "> 可出总造价 = A 有值 且 B/B1/O 齐全有值（C/I/K 由基数派生）。", "",
         "## 两种取值方式并列（差异来自「同名两处」）", "",
         "| 档 | 按标签匹配（会误取） | **按行序归属（采用）** |", "|---|---:|---:|"]
    for k in ("可出总造价", "只能到分部分项", "连分部分项也无源", "无汇总表"):
        L.append("| %s | %d | **%d** |" % (k, cl.get(k, 0), cp.get(k, 0)))
    L.append("| **合计** | **%d** | **%d** |" % (len(per), len(per)))
    L += ["", "> `其中：定额人工费` 在同一库里出现两次：分部分项段一条（有值）、单价措施段一条（多为 NULL）。",
          "> 按标签匹配会抓到分部分项那条，把「分部分项人工费」当成 B1，虚增「可出总造价」。", "",
          "## 各档缺哪几项（按行序归属）", "",
          "| 档 | 库数 | 缺 B | 缺 B1 | 缺 O |", "|---|---:|---:|---:|---:|"]
    for k in ("可出总造价", "只能到分部分项", "连分部分项也无源"):
        m = miss.get(k, Counter())
        L.append("| %s | %d | %d | %d | %d |" % (k, cp.get(k, 0), m["B"], m["B1"], m["O"]))
    L += ["", "## 六项键覆盖率（按行序归属）", "",
          "| 键 | 含义 | 有值库数 | 占比 |", "|---|---|---:|---:|"]
    tot = max(1, len(per))
    for k in KEYS:
        n = sum(1 for d in per if d["pos"][k] is not None)
        L.append("| %s | %s | %d | %.1f%% |" % (k, DESC[k], n, n / tot * 100))
    L += ["", "## 可出总造价的库（前 20）", ""]
    ok = [d for d in per if tier(d, "pos") == "可出总造价"]
    for d in ok[:20]:
        L.append("- `%s`" % d["db"])
    if not ok:
        L.append("**无。**")
    L += ["", "## 只能到分部分项的库（前 20）", ""]
    for d in [x for x in per if tier(x, "pos") == "只能到分部分项"][:20]:
        lack = "、".join(k for k in ("B", "B1", "O") if d["pos"][k] is None)
        L.append("- `%s` —— 缺 %s" % (d["db"], lack))
    L += ["", "## 标签词表（按出现库数，top 24）", "", "| 标签 | 库数 |", "|---|---:|"]
    for lbl, n in vocab.most_common(24):
        L.append("| %s | %d |" % (lbl, n))
    if errs:
        L += ["", "## 读不了的", ""] + ["- `%s` —— %s" % (r, w) for r, w in errs[:20]]
    L += ["", "## 汇总", "", "扫描库 %d ｜ 读不了 %d ｜ 有汇总表 %d"
          % (len(per) + len(errs), len(errs), sum(1 for d in per if d["has_table"])), ""]

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(L))
    print("\n".join(L[:40]))
    print("\n→ %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())

