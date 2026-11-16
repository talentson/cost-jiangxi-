# -*- coding: utf-8 -*-
"""工程库 `project_summary` 汇总项读取 —— 报表侧**唯一实现**（2026-11-16 第二轮修订）。

规矩（Chief 2026-11-16）：金额汇总一律取 `project_summary` 汇总行；取不到就是 **None（缺源）**，
不是 0 —— 0 是一个结论（这项确实是 0），缺源是"不知道"，互换就是编造。

## 为什么改成「按段归属」而不是「按标签匹配」

真实广联达导出件的汇总表（合盛路，id 顺序即表内行序）：

    id=1  一  分部分项工程量清单计价合计   9,083,195.18   ← 段头，金额在这里
    id=5  1   其中：定额人工费             853,166.59      ← 属分部分项段
    id=8  二  单价措施项目清单计价合计         None          ← 段头
    id=9  3   其中：定额人工费                 None          ← 属单价措施段（真实件基本全空）

「其中：定额人工费」**在同一个库里出现两次**。按标签子串匹配会先抓到分部分项那条，
把「分部分项人工费」当成「单价措施人工费」——数据侧实测这一步让「可出总造价」从 0 虚增到 408 个库。

## 段头怎么认（三条，任一成立）

1. `seq` 是中文序号（一/二/三/四/五/六/七）——真实件与夹具都用这个；
2. 标签含「计价合计」；
3. 标签恰好是「规费」「税金」「增值税」。

段内的「其中：…」「5.1 …」这类行归当前段。**不按标签全局找**，`LABELS` 只用来认段头。

`Path.as_uri()` 打开：手拼 `file:D:/...` 会把路径里的 `#` 当 URI fragment，
含 `#` 的目录（如 `19#楼室外钢梯`）一律读成空库——全组踩过两次。

**表结构容错**：真实库有 `seq/src_row`；演示库与部分夹具只有 `id/label/amount/src`。
缺列时用行号当伪 seq，不因此读空。
"""

import os
import sqlite3
from decimal import Decimal as D, ROUND_HALF_UP
from pathlib import Path

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

CN_NUMS = ("一", "二", "三", "四", "五", "六", "七", "八")

# 段头 → 标签关键字（用于给段定名；第一个命中者为准）
HEAD_NAMES = (
    ("单价措施", ("单价措施",)),
    ("总价措施", ("总价措施",)),
    ("其他项目", ("其他项目",)),
    ("分部分项", ("分部分项",)),
    ("规费", ("规费",)),
    ("税金", ("税金", "增值税")),
)

# key → (段名, 段内取值规则)：None=段头行本身；元组=段内标签关键字
ITEM_RULES = {
    "A": ("分部分项", None),
    "B": ("单价措施", None),
    "B1": ("单价措施", ("人工",)),      # 「其中：定额人工费」或夹具「单价措施人工费」
    "O": ("其他项目", None),
    "C": ("总价措施", None),
    "I": ("规费", None),
    "K": ("税金", None),
}

SOURCES = {}


def _money(v):
    return D(str(v)).quantize(D("0.01"), rounding=ROUND_HALF_UP)


def project_db():
    return (os.environ.get("JXJIA_REPORT_PROJECT")
            or os.path.join(WS, "out", "demo_project", "project.db"))


def rows_raw():
    """按行序返回 [(id, seq, label, amount)]；缺 seq 列时用行号；读不了 → []。"""
    p = Path(project_db())
    if not p.exists():
        return []
    try:
        con = sqlite3.connect(p.as_uri() + "?mode=ro", uri=True)
    except Exception:
        return []
    try:
        cur = con.execute("select name from sqlite_master "
                          "where type='table' and name='project_summary'")
        if not cur.fetchone():
            return []
        cols = [d[1] for d in con.execute("pragma table_info(project_summary)")]
        has_seq = "seq" in cols
        sql = ("select id, seq, label, amount from project_summary order by id"
               if has_seq else
               "select id, '', label, amount from project_summary order by id")
        out = []
        for i, r in enumerate(con.execute(sql), 1):
            seq = r[1] if has_seq else str(i)
            out.append((r[0], str(seq or ""), str(r[2] or "").strip(), r[3]))
        return out
    except Exception:
        return []
    finally:
        con.close()


def _is_head(seq, label):
    return (str(seq).strip() in CN_NUMS
            or "计价合计" in label
            or label in ("规费", "税金", "增值税"))


def _head_name(label):
    for name, keys in HEAD_NAMES:
        if any(k in label for k in keys):
            return name
    return None


def segments():
    """[{名, 段头(id,seq,label,amount), 行[(id,seq,label,amount)]}] —— 按行序归段。"""
    segs, cur = [], None
    for rid, seq, label, amt in rows_raw():
        if _is_head(seq, label):
            name = _head_name(label) or "其他段"
            cur = {"名": name, "段头": (rid, seq, label, amt), "行": []}
            segs.append(cur)
        elif cur is not None:
            cur["行"].append((rid, seq, label, amt))
    return segs


_CACHE = {}


def item(key):
    """取汇总项；取不到 → None（缺源）。不回落常量、不回落 0。"""
    if key in _CACHE:
        return _CACHE[key]
    rule = ITEM_RULES.get(key)
    val, hit = None, None
    if not rule:
        st = "缺源：未知键 %s" % key
    else:
        segname, keys = rule
        seg = next((s for s in segments() if s["名"] == segname), None)
        if seg is None:
            st = "缺源：库内无「%s」段" % segname
        elif keys is None:
            rid, seq, label, amt = seg["段头"]
            hit = "id=%s %s" % (rid, label)
            val = None if amt in (None, "") else _money(amt)
            st = "有源" if val is not None else "缺源：段头行值空（id=%s）" % rid
        else:
            r = next((x for x in seg["行"] if any(k in x[2] for k in keys)), None)
            if r is None:
                st = "缺源：「%s」段内无标签（%s）" % (segname, "/".join(keys))
            else:
                hit = "id=%s %s" % (r[0], r[2])
                val = None if r[3] in (None, "") else _money(r[3])
                st = "有源" if val is not None else "缺源：行值空（id=%s）" % r[0]
    SOURCES[key] = {"来源": "project_summary", "库": project_db(), "行": hit,
                    "值": None if val is None else str(val), "状态": st}
    _CACHE[key] = val
    return val


def reset():
    _CACHE.clear()
    SOURCES.clear()
