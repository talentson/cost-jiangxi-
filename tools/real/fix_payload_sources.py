# -*- coding: utf-8 -*-
"""②③④ payload 补 sources/B_行/O_行/口径判定；status 改口径中性；说明规费税金来源。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()

# ① compute_fee 返回 sources，status 不再承担口径结论
old = '''    res = engine.summarize(regime, A, A1, A1_adj, A2, O=O, B=B,
                           other=other_rows, sources=sources)'''
new = '''    res = engine.summarize(regime, A, A1, A1_adj, A2, O=O, B=B,
                           other=other_rows, sources=sources)
    # status 只说明「这是试算」，**不承担口径结论**（口径由 _caliber_table 单独判）
    calc_status = "试算（口径未参与判定）"'''
assert old in s
s = s.replace(old, new, 1)
s = s.replace('''    status = "待核实" if regime.startswith("2024") else "可用"''',
              '''    status = calc_status''', 1)
s = s.replace('''            "缺源": res.get("缺源") or [], "rows_sum": res.get("rows_sum"),''',
              '''            "缺源": res.get("缺源") or [], "rows_sum": res.get("rows_sum"),
            "sources": sources,''', 1)

# ② 打印
s = s.replace('''    print("CALIBER_STATUS=%s（2024 口径未放行，不得出审定口径）" % r["status"]
          if regime.startswith("2024") else "CALIBER_STATUS=可用")''',
              '''    print("CALC_STATUS=%s ｜ 口径结论见下表（两者分列，不互相背书）" % r["status"])''', 1)

# ③ payload 增补
old_pay = '''               "缺源": r["缺源"],
               "rows_sum": r["rows_sum"], "status": r["status"],
               "口径判定表": caliber, "口径已判定": judged,'''
new_pay = '''               "缺源": r["缺源"],
               "rows_sum": r["rows_sum"], "status": r["status"],
               "sources": r.get("sources") or {},
               "B_行": r.get("B_行"), "O_行": r.get("O_行"),
               "口径判定": {
                   "级别": next((c["级别"] for c in caliber if str(c["级别"]) in ("1", "2", "3")
                                 and c["结论"] != "未登记"), None),
                   "依据": next((c["证据"] for c in caliber if str(c["级别"]) in ("1", "2", "3")
                                 and c["结论"] != "未登记"), None),
                   "是否判定": judged,
                   "性质": ("构建指定（init --classification 写入，未回核工程原件）" if judged
                            else "无证据（三级均未登记）"),
                   "口径结论不承担": "status 字段只表示试算，不作为口径依据",
               },
               "规费税金来源": ("规费/税金按取费公式计算（基数 A1/A2 与费率表），"
                             "非 project_summary 汇总行照抄；汇总行为空时 O/B 取 0 并标缺源"),
               "口径判定表": caliber, "口径已判定": judged,'''
assert old_pay in s
s = s.replace(old_pay, new_pay, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('payload 增补与 status 中性化完成')
