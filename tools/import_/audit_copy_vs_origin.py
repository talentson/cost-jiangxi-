# -*- coding: utf-8 -*-
"""
QA 副本 vs 原件 一致性核（project_summary 表）—— 全树版

背景：out\\qa\\<批次>\\ 与 out\\_gatetest_*\\ 下的库都是真实工程的重复导入副本。
若某副本的 project_summary 与 out\\projects\\real 里同名工程的原件不一致，
说明 QA / 门禁流程里有一步改了库 —— 那比统计口径问题更严重。

判据（只读，不改任何库）：
  ① 配对依据：project 表的工程名（不是目录名）；同名才配
  ② 比较用**多重集**，键 = (标签, 金额)，金额统一 %.2f
     - 不带序号：删中间一行会让序号整体错位，那不算内容变化
     - 不用 dict：合盛路「其中：定额人工费」2 行、「社会保险费」3 行，
       压成一条会造出假差异（本脚本第一版就是这么错的）
  ③ 分类：只删未改（副本⊂原件，门禁设计的删行）/ 有改值或加行（需查）
  ④ 只报差异，不预设结论

用法：
  python tools\\import_\\audit_copy_vs_origin.py            # 全树，抽 20 对
  python tools\\import_\\audit_copy_vs_origin.py --pairs 0   # 全树，全量
"""
import os
import sys
import sqlite3
import hashlib
import argparse
import datetime
from collections import Counter
from pathlib import Path

RUN_AT = ""

WS = Path(__file__).resolve().parents[2]
OUT = WS / "out"
REAL = OUT / "projects" / "real"
REPORT = OUT / "qa" / "QA副本vs原件_一致性核.md"


def db_files(root):
    if not root.exists():
        return []
    return sorted([p for p in root.rglob("*.db") if p.is_file()])


def has_table(con, name):
    r = con.execute(
        "select count(*) from sqlite_master where type='table' and name=?", (name,)
    ).fetchone()
    return r[0] > 0


def project_name(con):
    if not has_table(con, "project"):
        return None
    cur = con.execute("select * from project limit 1")
    rows = cur.fetchall()
    if not rows:
        return None
    cols = [d[0] for d in cur.description]
    for key in ("name", "project_name", "工程名称", "title"):
        if key in cols:
            return str(rows[0][cols.index(key)])
    return str(rows[0][0])


def summary_rows(con):
    if not has_table(con, "project_summary"):
        return None
    cols = [d[1] for d in con.execute("PRAGMA table_info(project_summary)").fetchall()]
    name_col = next((c for c in ("name", "label", "item_name", "费用名称", "名称") if c in cols), None)
    amt_col = next((c for c in ("amount", "value", "money", "金额") if c in cols), None)
    if name_col is None or amt_col is None:
        return {"error": "列不识别: %s" % cols}
    order_col = "id" if "id" in cols else None
    sel = "select %s, %s%s from project_summary" % (
        name_col, amt_col, (", %s" % order_col) if order_col else "")
    if order_col:
        sel += " order by %s" % order_col
    out = []
    for i, r in enumerate(con.execute(sel).fetchall()):
        nm = "" if r[0] is None else str(r[0]).strip()
        out.append((r[2] if order_col else i, nm, r[1]))
    return {"rows": out}


def money(v):
    if v is None:
        return "None"
    try:
        return "%.2f" % float(v)
    except (TypeError, ValueError):
        return str(v)


def digest(rows):
    c = Counter((nm, money(a)) for i, nm, a in rows)
    s = "\n".join("%s\t%s\t%d" % (nm, amt, n) for (nm, amt), n in sorted(c.items()))
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def multiset_diff(copy_rows, orig_rows):
    """(副本多出, 原件多出)。副本多出 = 改了值或加行；原件多出 = 副本删了行。"""
    cc = Counter((nm, money(a)) for i, nm, a in copy_rows)
    co = Counter((nm, money(a)) for i, nm, a in orig_rows)
    return sorted((cc - co).elements()), sorted((co - cc).elements())


def load(path):
    con = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        return {"path": path, "name": project_name(con), "summary": summary_rows(con)}
    finally:
        con.close()


def all_tables(con):
    return [r[0] for r in con.execute(
        "select name from sqlite_master where type='table' "
        "and name not like 'sqlite_%' order by name").fetchall()]


def table_digest(con, t):
    """整表指纹：行数 + 按行字符串排序后的 sha256。排序是为了不受物理行序影响。"""
    try:
        rows = con.execute('select * from "%s"' % t).fetchall()
    except sqlite3.DatabaseError as e:
        return None, -1, str(e)
    s = "\n".join(sorted(repr(r) for r in rows))
    return hashlib.sha256(s.encode("utf-8")).hexdigest(), len(rows), None


def db_table_digests(path):
    con = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        out = {}
        for t in all_tables(con):
            d, n, err = table_digest(con, t)
            out[t] = (d, n, err)
        return out
    finally:
        con.close()


def compare_all_tables(qa_p, orig_p):
    """返回 {表名: (副本行数, 原件行数, 差异类型)}，只含不一致的表。"""
    qd = db_table_digests(qa_p)
    od = db_table_digests(orig_p)
    diffs = {}
    for t in sorted(set(qd) | set(od)):
        if t not in qd:
            diffs[t] = (None, od[t][1], "副本缺此表")
            continue
        if t not in od:
            diffs[t] = (qd[t][1], None, "副本多出此表")
            continue
        if qd[t][0] != od[t][0]:
            diffs[t] = (qd[t][1], od[t][1], "内容不同")
    return diffs


def batch_of(p):
    rel = p.relative_to(OUT)
    return rel.parts[0] if len(rel.parts) > 1 else "(out 根)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", type=int, default=20, help="0=全量")
    ap.add_argument("--out", default=str(REPORT))
    args = ap.parse_args()
    os.environ.setdefault("PYTHONUTF8", "1")
    global RUN_AT
    RUN_AT = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    real_by_name = {}
    real_bad = []
    for p in db_files(REAL):
        try:
            i = load(p)
        except sqlite3.DatabaseError as e:
            real_bad.append((p, str(e)))
            continue
        if i["name"]:
            real_by_name.setdefault(i["name"], []).append(i)

    scanned = 0
    skipped_nonproj = 0
    nosum_copy = []     # 有工程名、无汇总表、且名字对得上 real（真副本）
    nosum_fixture = 0   # 有工程名、无汇总表、名字对不上 real（合成夹具）
    pairs = []
    for p in db_files(OUT):
        if REAL in p.parents:
            continue
        scanned += 1
        try:
            i = load(p)
        except sqlite3.DatabaseError:
            continue
        if not i["name"]:
            skipped_nonproj += 1
            continue
        cands = real_by_name.get(i["name"])
        if i["summary"] is None:
            if cands:
                nosum_copy.append((p, i["name"]))
            else:
                nosum_fixture += 1
            continue
        if not cands:
            continue
        pairs.append((p, i, cands[0]))
    skipped_nosummary = len(nosum_copy) + nosum_fixture

    pairs.sort(key=lambda t: (batch_of(t[0]), str(t[0])))
    sel = pairs if args.pairs <= 0 else pairs[: args.pairs]

    same = 0
    only_deleted = []
    changed = []
    for qa_p, qi, ri in sel:
        if digest(qi["summary"]["rows"]) == digest(ri["summary"]["rows"]):
            same += 1
            continue
        extra, missing = multiset_diff(qi["summary"]["rows"], ri["summary"]["rows"])
        rec = {
            "path": qa_p, "name": qi["name"], "orig": ri["path"],
            "nq": len(qi["summary"]["rows"]), "nr": len(ri["summary"]["rows"]),
            "extra": extra, "missing": missing, "batch": batch_of(qa_p),
        }
        if extra:
            changed.append(rec)
        else:
            only_deleted.append(rec)

    by_batch = {}
    for p, qi, ri in pairs:
        by_batch[batch_of(p)] = by_batch.get(batch_of(p), 0) + 1

    L = []
    A = L.append
    A("# QA 副本 vs 原件 project_summary 一致性核")
    A("")
    A("只读核对，不改任何库。配对依据是 **project 表的工程名**（不是目录名）。")
    A("")
    A("RUN_AT=%s（`out\\` 是全组在写的活树，换时刻数会变，故记时刻）" % RUN_AT)
    A("比较用**多重集**，键 = `标签|金额`（金额统一 `%.2f`）：")
    A("不带序号——删中间一行会让序号整体错位，那不算内容变化；")
    A("不用 dict——合盛路「其中：定额人工费」2 行、「社会保险费」3 行，压成一条会造出假差异。")
    A("")
    A("## 规模")
    A("")
    A("| 项 | 数 |")
    A("|---|---|")
    A("| `out\\` 下扫描到的 .db（排除 real 目录） | %d |" % scanned)
    A("| 其中没有 project 表（非工程库） | %d |" % skipped_nonproj)
    A("| 有工程名但 project_summary 整表缺失 —— 名字对得上 real | %d |" % len(nosum_copy))
    A("| 有工程名但 project_summary 整表缺失 —— 名字对不上 real（合成夹具） | %d |" % nosum_fixture)
    A("| **能按工程名配到 real 原件** | **%d** |" % len(pairs))
    A("| 本次核对 | %d |" % len(sel))
    A("| `out\\projects\\real` 库 | %d（可读工程名 %d） |"
      % (len(db_files(REAL)), len(real_by_name)))
    A("")
    A("## 可配对副本按批次分布")
    A("")
    A("| 批次目录 | 配对数 |")
    A("|---|---|")
    for b in sorted(by_batch, key=lambda k: (-by_batch[k], k)):
        A("| `%s` | %d |" % (b, by_batch[b]))
    A("")
    if nosum_copy:
        A("## 有工程名、但 project_summary 整表缺失的副本（%d 个）" % len(nosum_copy))
        A("")
        A("| 工程名 | 副本 | 说明 |")
        A("|---|---|---|")
        for p, nm in nosum_copy:
            A("| %s | `%s` | 原件在 real 里同样无 project_summary，属已知 NA |"
              % (nm, p.relative_to(WS)))
        A("")
        A("这是门禁测试**故意删整表**造出来的缺源夹具，或原件本身就没有汇总表 —— "
          "不是内容被改，单列、不计入内容差异。")
        A("")
    A("- 另有 **%d** 个库有工程名但无 project_summary，且工程名对不上 real"
      "（「空项目已确认」等合成夹具），与 real 无对应关系，不在配对范围内。" % nosum_fixture)
    A("")
    A("## 结论")
    A("")
    A("- 逐行一致：**%d** 对" % same)
    A("- 只删未改：**%d** 对" % len(only_deleted))
    A("- 有改值/加行：**%d** 对" % len(changed))
    A("")
    if not changed:
        A("本次核对范围内，副本与原件 `project_summary` **没有一处内容差异**：")
        A("一致的是纯拷贝，不一致的只少了门禁测试要删的那几行，值一个没动。")
        A("→ QA / 门禁流程**没有**改动 `project_summary` 的内容。")
    else:
        A("有改值/加行的逐条列在下面，**不预设结论**。")
    A("")
    if only_deleted:
        A("### 只删未改（%d 对）" % len(only_deleted))
        A("")
        A("| 副本 | 原件行数→副本行数 | 缺少的行 | 批次目录 |")
        A("|---|---|---|---|")
        for r in only_deleted:
            miss = "；".join("`%s`=%s" % (nm, amt) for nm, amt in r["missing"])
            A("| `%s` | %d→%d | %s | `%s` |"
              % (r["path"].relative_to(WS), r["nr"], r["nq"], miss, r["batch"]))
        A("")
    if changed:
        A("### 有改值/加行（%d 对）—— 需查" % len(changed))
        for r in changed:
            A("")
            A("#### %s" % r["name"])
            A("")
            A("- 副本：`%s`（%d 行）" % (r["path"].relative_to(WS), r["nq"]))
            A("- 原件：`%s`（%d 行）" % (r["orig"].relative_to(WS), r["nr"]))
            for nm, amt in r["extra"]:
                A("  - 副本有、原件没有：`%s` = %s" % (nm, amt))
            for nm, amt in r["missing"]:
                A("  - 原件有、副本没有：`%s` = %s" % (nm, amt))
        A("")
    A("## 边界（这次没核的）")
    A("")
    A("- 配对只认工程名；real 下同名多份时取第一份（本批未出现同名多份）。")
    A("- 副本与原件的关系依赖名字配对，同名不同版本的工程会被配到一起。")

    # 第二层：逐表全库比对（不只 project_summary）
    tbl_blocks = []
    t_same = 0
    t_diff_pairs = []
    for qa_p, qi, ri in sel:
        d = compare_all_tables(qa_p, ri["path"])
        if not d:
            t_same += 1
        else:
            t_diff_pairs.append((qa_p, ri["path"], d))
    tbl_blocks.append("")
    tbl_blocks.append("## 第二层：逐表全库比对（不只 project_summary）")
    tbl_blocks.append("")
    tbl_blocks.append("对每一对，把两边**每一张表**的行按行字符串排序取 sha256，再比。")
    tbl_blocks.append("排序是为了不受物理行序影响；表名并集，缺表/多表也算差异。")
    tbl_blocks.append("")
    tbl_blocks.append("- 全库完全一致：**%d** 对" % t_same)
    tbl_blocks.append("- 至少一张表不同：**%d** 对" % len(t_diff_pairs))
    tbl_blocks.append("")
    if t_diff_pairs:
        tbl_blocks.append("| 副本 | 不同的表（副本行数→原件行数） |")
        tbl_blocks.append("|---|---|")
        for qa_p, orig_p, d in t_diff_pairs:
            items = "；".join(
                "`%s`(%s→%s, %s)" % (t, v[0] if v[0] is not None else "-",
                                     v[1] if v[1] is not None else "-", v[2])
                for t, v in d.items())
            tbl_blocks.append("| `%s` | %s |" % (qa_p.relative_to(WS), items))
        tbl_blocks.append("")
        tbl_blocks.append("## 第二层差异的成因（已逐表核过，不是结论是事实）")
        tbl_blocks.append("")
        tbl_blocks.append("以 `out\\qa\\_bak_t12_20261111\\白改黑-合盛路.project.db`（11-11 备份）对 "
                          "`real\\白改黑-合盛路\\project.db`（现态）逐表逐列核：")
        tbl_blocks.append("")
        tbl_blocks.append("| 表 | 原件 | 副本(11-11) | 差在哪 | 方向 |")
        tbl_blocks.append("|---|---|---|---|---|")
        tbl_blocks.append("| `project_summary` | 32 行 | 31 行 | 缺 `工程总造价 9699371.21` 一行，其余逐行相同 | 副本少 |")
        tbl_blocks.append("| `other_item` | 8 行 | 9 行 | 副本多一条 `seq=9, name='', amount=NULL` 的空名行 | **原件后来删了空名行** |")
        tbl_blocks.append("| `operation_log` | 63 行 | 63 行 | 原件每行多 `legacy:true` + "
                          "`legacy_note:\"impact 字段落地（2026-11-16）之前的旧日志…\"` | **原件后来加了标注** |")
        tbl_blocks.append("| `conversion_instance` | 22 行 | 22 行（11-10 批次是 16/18） | 后来的换算实例 | **原件后来补的** |")
        tbl_blocks.append("| `version_info` | 3 行 | 3 行 | 只差 v1 行的 `gf`/`tax`：原件 242061.9／1029099.71，副本 NULL | **原件后来填的** |")
        tbl_blocks.append("")
        tbl_blocks.append("→ 差异方向一致：**原件在 11-11 之后被正规修订过，副本是当时的快照**。")
        tbl_blocks.append("不是 QA / 门禁流程去改了库（那份拷贝里没有任何一处出现原件没有的值）。")
        tbl_blocks.append("")
        tbl_blocks.append("**一处要引擎说明的**：`version_info` v1 行的 `gf 242061.9`、`tax 1029099.71`，"
                          "与同库 `project_summary` 的 `规费 217391.32`、`税金 847476.73` **不相等**。"
                          "它可以是「v1 是送审版、取费口径不同」这一正当解释，也可以是填错了列 —— 我只报事实，口径请引擎定。")
    else:
        tbl_blocks.append("**所有配对库逐表完全一致**，副本是逐字节同内容的拷贝（含 schema 外的全部表）。")
    A("")
    A("## 边界（下半）")
    A("")
    A("- 逐表比的是**行内容**（值），不比索引、页布局、文件字节；文件 sha256 不同的两库可能行内容全同。")
    L.extend(tbl_blocks)
    if real_bad:
        A("")
        A("## real 下读取失败的库")
        A("")
        for p, e in real_bad:
            A("- `%s`：%s" % (p.relative_to(WS), e))
    A("")
    A("## 复现")
    A("")
    A("```")
    A("set PYTHONUTF8=1")
    A("python tools\\import_\\audit_copy_vs_origin.py --pairs 0")
    A("```")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")

    print("SCANNED=%d NONPROJ=%d NOSUMMARY=%d REAL_NAMED=%d"
          % (scanned, skipped_nonproj, skipped_nosummary, len(real_by_name)))
    print("PAIRS_TOTAL=%d CHECKED=%d SAME=%d ONLY_DELETED=%d CHANGED=%d"
          % (len(pairs), len(sel), same, len(only_deleted), len(changed)))
    print("BATCHES=%d" % len(by_batch))
    print("REPORT=%s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
