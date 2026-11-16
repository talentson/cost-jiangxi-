# -*- coding: utf-8 -*-
"""回答一个问题：广联达「江西2004序列定额」在 out\\gld.sqlite 里有什么、缺什么，
以及它与 sjms 那套（out\\sjms_quota.sqlite）是不是同一套。

判「同一套」的红线是四项同值：编号、名称、单位、基价。本脚本只能测前两项，
后两项在 gld 侧有没有字段，一并查清——缺哪项就明写缺，不用「编号像」当证据。
"""
import os
import sqlite3
import sys
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))     # tools\info_price
WS = os.path.dirname(os.path.dirname(HERE))            # 工程根
sys.stdout.reconfigure(encoding="utf-8")


def ro(path):
    """只读打开。路径含中文，URI 形式必须①反斜杠转正斜杠 ②百分号转义，否则 sqlite 报 unable to open。"""
    p = os.path.abspath(path).replace("\\", "/")
    return sqlite3.connect("file:///%s?mode=ro" % quote(p, safe="/:"), uri=True)


GLD = ro(os.path.join(WS, "out", "gld.sqlite"))
SJMS = os.path.join(WS, "out", "sjms_quota.sqlite")

g = GLD
print("== gld.sqlite norm_item 列：%s"
      % [d[1] for d in g.execute("pragma table_info(norm_item)")])
print("== 有基价/单位字段吗：%s"
      % ("无" if not any(c[1] in ("base_price", "unit", "price", "jijia")
                         for c in g.execute("pragma table_info(norm_item)")) else "有"))
print()
print("== 2004 序列按分册：")
rows = list(g.execute("select book, count(*) from norm_item where series='江西2004序列定额' "
                      "group by book order by 2 desc"))
for b, n in rows:
    print("   %-28s %6d" % (b, n))
print("   合计 %d 条，%d 个分册" % (sum(n for _, n in rows), len(rows)))
print()
print("== 样本 5 条：")
for r in g.execute("select book, code, name from norm_item where series='江西2004序列定额' "
                   "limit 5"):
    print("   %s | %s | %s" % r)
print()
print("== 其他表里有没有 2004 的单位/基价：")
for t in ("text_table", "std_conv", "std_conv_struct", "material"):
    cols = [d[1] for d in g.execute("pragma table_info(%s)" % t)]
    print("   %-16s %s" % (t, cols))

# 与 sjms 对比：编号+名称两项
if os.path.isfile(SJMS):
    s = sqlite3.connect("file:%s?mode=ro" % SJMS.replace("\\", "/"), uri=True)
    scol = [d[1] for d in s.execute("pragma table_info(quota)")]
    print("\n== sjms_quota.quota 列：%s" % scol)
    gl = {c: n for c, n in g.execute(
        "select code, name from norm_item where series='江西2004序列定额'")}
    tot = same = diff = 0
    samples = []
    for code, name in s.execute("select 编号, 名称 from quota"):
        if code not in gl:
            continue
        tot += 1
        if (gl[code] or "").strip() == (name or "").strip():
            same += 1
        else:
            diff += 1
            if len(samples) < 5:
                samples.append((code, name, gl[code]))
    print("   同编号可比 %d 条；名称完全相同 %d 条（%.1f%%）；名称不同 %d 条"
          % (tot, same, (same / tot * 100) if tot else 0, diff))
    for c, a, b in samples:
        print("     差异 %s  sjms=%r  gld2004=%r" % (c, a, b))
    print("\n   缺项：gld 侧 2004 序列没有单位、没有基价字段 → 四项同值判不了；"
          "按红线不得用 sjms 基价代替。")
else:
    print("\n缺 %s，无法比对" % SJMS)
