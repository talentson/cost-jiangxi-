# -*- coding: utf-8 -*-
"""验证：用真实配对建「清单名→定额」映射，能否补上语义映射缺口（留一法）。

方法：对每条可评清单，用**排除自身**的配对建映射，再与 suggest 结果合并排序。
对照：不含映射直查的现基线。留一避免训练=测试的自证。
"""
import os
import re
import sqlite3
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, WS)

from tools.engine.quota_match import suggest  # noqa: E402
from tools.model.project import BillItem  # noqa: E402

DB = os.path.join(WS, "out", "sjms_quota.sqlite")


def norm(s):
    """名称归一：去空白、全角括号转半角、去标点噪声。"""
    s = str(s or "").replace("\n", "").replace("\r", "")
    s = s.replace("（", "(").replace("）", ")").replace("，", ",").replace("、", ",")
    s = re.sub(r"\s+", "", s)
    return s


con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
in_db = {r[0] for r in con.execute("SELECT DISTINCT 编号 FROM quota")}

# 与 eval_match_gold 同口径：名称取原表，feature/unit 取 std13（按前 9 位）
std13 = {}
for code13, n13, f13, u13 in con.execute(
    'SELECT "项目编码","项目名称","项目特征","计量单位" FROM std13_bill'
):
    k = "".join(ch for ch in str(code13 or "") if ch.isdigit())[:9]
    if k and k not in std13:
        std13[k] = (str(n13 or ""), str(f13 or ""), str(u13 or ""))

# 与 eval_match_gold 完全同口径：单一来源 + **逐行**丢弃库外定额，再按编码聚合
rows = []
for code, name, qno in con.execute(
    "SELECT 清单编码, COALESCE(清单名称,''), 定额编号 FROM bill_quota_map_nas_named"
):
    if not name or qno not in in_db:
        continue
    rows.append((code, name, qno))
con.close()
print("有名称的真实配对 = %d 行 ｜ 清单 %d 个" % (len(rows), len({r[0] for r in rows})))

gold = defaultdict(set)
nameof = {}
for code, name, qno in rows:
    gold[code].add(qno)
    nameof.setdefault(code, name)
usable = {c: g for c, g in gold.items() if g}
print("可评清单（同 eval_match_gold 口径）= %d" % len(usable))

# 逐条留一：用排除自身的配对建映射
pair_by_code = defaultdict(list)
for code, name, qno in rows:
    pair_by_code[code].append((norm(name), qno))

alias_all = Counter()
for code, name, qno in rows:
    alias_all[(norm(name), qno)] += 1


def alias_for(code, exclude=True):
    a = Counter(alias_all)
    if exclude:
        for nm, qno in pair_by_code.get(code, []):
            a[(nm, qno)] -= 1
            if a[(nm, qno)] <= 0:
                del a[(nm, qno)]
    d = defaultdict(Counter)
    for (nm, qno), n in a.items():
        d[nm][qno] = n
    return d


def run(mode):
    """mode: base=只用 suggest；alias=映射优先；mix=映射补进候选前列。"""
    t1 = t3 = n = 0
    hits_by_alias = 0
    for code, g in usable.items():
        name = nameof.get(code, "")
        k9 = "".join(ch for ch in str(code) if ch.isdigit())[:9]
        _sn, feat, unit = std13.get(k9, ("", "", ""))
        b = BillItem(code=code, name=name, feature=feat, unit=unit, qty=0, price=0, amount=0)  # type: ignore[arg-type]
        base = [q for q, _ in suggest(b, k=10)]
        cand = list(base)
        if mode in ("alias", "mix"):
            a = alias_for(code)
            mapped = [q for q, _ in a.get(norm(name), Counter()).most_common()]
            if mapped:
                hits_by_alias += 1
            if mode == "alias":
                cand = mapped + [q for q in base if q not in mapped]
            else:
                cand = mapped + base
        seen, uniq = set(), []
        for q in cand:
            if q not in seen:
                seen.add(q)
                uniq.append(q)
        n += 1
        if uniq[:1] and uniq[0] in g:
            t1 += 1
        if any(q in g for q in uniq[:3]):
            t3 += 1
    print("[%s] n=%d Top1=%d (%.2f%%) Top3=%d (%.2f%%) ｜ 映射有候选的清单 %d"
          % (mode, n, t1, 100.0 * t1 / (n or 1), t3, 100.0 * t3 / (n or 1), hits_by_alias))


for m in ("base", "alias", "mix"):
    run(m)
