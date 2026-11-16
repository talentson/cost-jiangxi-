# -*- coding: utf-8 -*-
"""B1 按段归属取：project_summary 里「其中：定额人工费」出现两次，
   只有落在「单价措施」段内那条才是 B1（按标签子串会抓到分部分项那条，虚增 408 倍）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()

anchor = "def compute_fee(con, regime):"
helper = '''# project_summary 的段落头（按出现顺序切换当前段）。真实广联达导出件的固定结构：
#   分部分项… → 措施项目合计 → 单价措施项目清单计价合计 → 总价措施项目清单计价合计
#   → 其他项目清单计价合计 → 规费 → 税金 → 工程总造价
SUMMARY_SECTIONS = (
    ("分部分项", ("分部分项工程量清单计价合计", "分部分项工程费")),
    ("措施", ("措施项目合计",)),
    ("单价措施", ("单价措施项目清单计价合计", "单价措施项目费")),
    ("总价措施", ("总价措施项目清单计价合计", "总价措施项目费")),
    ("其他项目", ("其他项目清单计价合计", "其他项目费")),
    ("规费", ("规费",)),
    ("税金", ("税金",)),
    ("总造价", ("工程总造价", "总造价")),
)
LABOR_ALIASES = ("其中：定额人工费", "单价措施人工费", "单价措施人工", "定额人工费")
MACHINE_ALIASES = ("其中：定额机械费", "单价措施机械费", "定额机械费")


def _summary_map(con):
    """按**段归属**取汇总项（唯一实现）。

    返回 {"B","B1","O","C","I","K","总造价","A"} 与 {"来源":{键:标签}, "段":{键:段名}}；
    取不到的值是 None（缺源），不是 0。
    为什么不按标签子串：真实件里「其中：定额人工费」在同一库出现两次（分部分项段有值、
    单价措施段 NULL），子串匹配会抓到前者，把分部分项人工费当成单价措施人工费。
    """
    if "project_summary" not in _tables(con):
        return {}, {}, {}
    rows = [(r["id"], str(r["label"] or ""), r["amount"])
            for r in con.execute("select id,label,amount from project_summary order by id")]
    out, src, sect = {}, {}, {}
    cur = None
    for _id, label, amount in rows:
        hit_head = None
        for name, needles in SUMMARY_SECTIONS:
            if any(n in label for n in needles):
                hit_head = name
                break
        if hit_head:
            cur = hit_head
            if hit_head == "单价措施":
                out.setdefault("B", amount); src.setdefault("B", label); sect.setdefault("B", cur)
            elif hit_head == "总价措施":
                out.setdefault("C", amount); src.setdefault("C", label); sect.setdefault("C", cur)
            elif hit_head == "其他项目":
                out.setdefault("O", amount); src.setdefault("O", label); sect.setdefault("O", cur)
            elif hit_head == "规费":
                out.setdefault("I", amount); src.setdefault("I", label); sect.setdefault("I", cur)
            elif hit_head == "税金":
                out.setdefault("K", amount); src.setdefault("K", label); sect.setdefault("K", cur)
            elif hit_head == "总造价":
                out.setdefault("总造价", amount); src.setdefault("总造价", label)
            elif hit_head == "分部分项":
                out.setdefault("A", amount); src.setdefault("A", label); sect.setdefault("A", cur)
            continue
        if cur == "单价措施" and any(a == label.strip() for a in LABOR_ALIASES):
            out.setdefault("B1", amount); src.setdefault("B1", label); sect.setdefault("B1", cur)
        elif cur == "单价措施" and any(a == label.strip() for a in MACHINE_ALIASES):
            out.setdefault("B1_machine", amount); src.setdefault("B1_machine", label)
    return out, src, sect


'''
assert anchor in s and '_summary_map' not in s
s = s.replace(anchor, helper + anchor, 1)

# compute_fee 改用 _summary_map
old = '''    o_val, o_lab = _summary_row("其他项目")
    b_val, b_lab = _summary_row("单价措施")
    b1_val, b1_lab = _summary_row("单价措施人工")'''
new = '''    _m, _msrc, _msect = _summary_map(con)
    o_val, o_lab = _m.get("O"), _msrc.get("O", "其他项目清单计价合计")
    b_val, b_lab = _m.get("B"), _msrc.get("B", "单价措施项目清单计价合计")
    b1_val, b1_lab = _m.get("B1"), _msrc.get("B1", "单价措施段·其中：定额人工费")'''
assert old in s
s = s.replace(old, new, 1)

# 记录段归属，便于追溯
s = s.replace('''            "B1": _s(b1_val),
            "B1_行": b1_lab if b1_val is not None else None,''',
'''            "B1": _s(b1_val),
            "B1_行": b1_lab if b1_val is not None else None,
            "汇总段归属": _msect,''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('_summary_map（按段归属）已加，compute_fee 已改用它')
