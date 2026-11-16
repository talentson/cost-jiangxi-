# -*- coding: utf-8 -*-
"""P0 修复三：cmd_fee 出「口径判定表」；口径未定则不出 total（fee_result.total=NULL，exit 2）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()

anchor = "def cmd_fee(a):"
helper = '''def _caliber_table(con, regime):
    """口径判定表：合同 → 招标/签约日期 → ClassificationID，逐级取第一个有证据的。

    返回 (表, 是否判定成立)。**无证据即「未登记」，不得拿 --regime 的默认值当结论**。
    """
    proj = con.execute("select * from project limit 1").fetchone()
    keys = proj.keys() if proj is not None else []

    def _v(k):
        return (proj[k] if (proj is not None and k in keys and proj[k] not in (None, "")) else "")

    rows, hit = [], None
    for lvl, name in ((1, "合同约定"), (2, "招标/签约日期"), (3, "ClassificationID")):
        if lvl == 1:
            ev = _v("caliber_contract") or _v("contract_no")
        elif lvl == 2:
            ev = _v("caliber_bid_date") or _v("bid_date") or _v("sign_date")
        else:
            ev = _v("classification_id")
        rows.append({"级别": lvl, "依据": name,
                     "证据": ev or "未登记（工程库内无该字段值）",
                     "结论": ev or "未登记"})
        if ev and hit is None:
            hit = lvl
    rows.append({"级别": "旁证", "依据": "源件元数据",
                 "证据": "原 GBQ4 样本 Config.ini: Region=江西 / ClassificationID=JiangXi2004 / 模板=清单计价（数据侧实测）",
                 "结论": "导出件 .xls 不含该元数据，只能作旁证，不能作为判定依据"})
    rows.append({"级别": "本次试算", "依据": "--regime 入参",
                 "证据": regime, "结论": "人工声明，非判定"})
    rows.append({"级别": "结论", "依据": "三级判定",
                 "证据": "" if hit else "三级均无登记值",
                 "结论": ("口径已判定（第 %d 级）" % hit) if hit else "口径待核实"})
    return rows, bool(hit)


'''
assert anchor in s and '_caliber_table' not in s
s = s.replace(anchor, helper + anchor, 1)

old_tail = '''    print("CALIBER_STATUS=%s（2024 口径未放行，不得出审定口径）" % r["status"]
          if regime.startswith("2024") else "CALIBER_STATUS=可用")
    print("取费（%s）：A=%s A1=%s A1调整=%s A2=%s → 总造价=%s"
          % (regime, r["A"], r["A1"], r["A1_adj"], r["A2"], r["total"]))
    for row in r["rows"]:
        print("  %-4s %-32s %14s" % (row[0], row[1], row[2]))
    payload_items = [{"code": it["code"], "name": it["name"], "unit": it["unit"],
                      "qty": it["qty"], "unit_price": it["unit_price"] or "0",
                      "amount": it["amount"] or "0"} for it in r["items"]]
    con.execute("insert into fee_result(regime,payload,total,created_at)"
                " values(?,?,?,datetime('now'))",
                (regime, json.dumps({"items": payload_items, "rows": r["rows"],
                                     "A": r["A"], "A1": r["A1"], "A2": r["A2"],
                                     "status": r["status"]}, ensure_ascii=False),
                 r["total"]))
    con.commit()
    con.close()
    print("OK fee regime=%s total=%s" % (regime, r["total"]))
    return 0'''

new_tail = '''    print("CALIBER_STATUS=%s（2024 口径未放行，不得出审定口径）" % r["status"]
          if regime.startswith("2024") else "CALIBER_STATUS=可用")
    caliber, judged = _caliber_table(con, regime)
    print("  口径判定表：")
    for c in caliber:
        print("    %-4s %-16s %s → %s" % (c["级别"], c["依据"], c["证据"][:44], c["结论"]))
    print("其他项目费=%s（%s）｜单价措施费=%s（%s）｜缺源：%s"
          % (r["O"], "有源" if r["O"] != "0" else "无源或 0",
             r["B"], "有源" if r["B"] != "0" else "无源或 0",
             "、".join(r["缺源"]) or "无"))
    print("取费（%s 试算）：A=%s A1=%s A1调整=%s A2=%s"
          % (regime, r["A"], r["A1"], r["A1_adj"], r["A2"]))
    for row in r["rows"]:
        if "总造价" in str(row[1]):
            continue      # 口径未定时不印总造价，避免被当成结论
        print("  %-4s %-32s %14s" % (row[0], row[1], row[2]))
    payload_items = [{"code": it["code"], "name": it["name"], "unit": it["unit"],
                      "qty": it["qty"], "unit_price": it["unit_price"] or "0",
                      "amount": it["amount"] or "0"} for it in r["items"]]
    payload = {"items": payload_items, "rows": r["rows"],
               "A": r["A"], "A1": r["A1"], "A2": r["A2"],
               "O": r["O"], "B": r["B"], "缺源": r["缺源"],
               "rows_sum": r["rows_sum"], "status": r["status"],
               "口径判定表": caliber, "口径已判定": judged,
               "未组价清单": r["missing"],
               "总造价状态": ("试算（口径已判定）" if judged else "未出（口径待核实）")}
    con.execute("insert into fee_result(regime,payload,total,created_at)"
                " values(?,?,?,datetime('now'))",
                (regime, json.dumps(payload, ensure_ascii=False),
                 (r["total"] if judged else None)))
    con.commit()
    con.close()
    if not judged:
        print("FEE_RESULT=TOTAL_UNVERIFIED 口径待核实：三级判定均无登记值，")
        print("  按组内契约不出总造价（fee_result.total=NULL）；表-04/XML 不得据此出件。")
        print("  Σ组成行=%s（与试算总造价一致，但口径未定故不采用）" % r["rows_sum"])
        return 2
    print("OK fee regime=%s total=%s（Σ组成行=%s）" % (regime, r["total"], r["rows_sum"]))
    return 0'''
assert old_tail in s
s = s.replace(old_tail, new_tail, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('cmd_fee 口径判定表 + total 门槛 已加')
