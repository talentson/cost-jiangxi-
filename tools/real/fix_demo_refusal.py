# -*- coding: utf-8 -*-
# ARCHIVED：一次性改写脚本（已执行完毕），正文含决策前作废值 140092.10 / 140054.42
# ——它是"当时把这些旧金额替换掉"的证据串，删掉等于毁证据；仅供历史对照，不得引用。
"""demo_run：把「缺源即拒出」当成预期结果，不算失败步骤；docstring 里的旧金额一并删掉。"""
p = r'tools\demo_run.py'
s = open(p, encoding='utf-8-sig').read()

s = s.replace('''  DEMO total_2013=140092.10 total_2024=140054.42
  DEMO caliber_2013=可用 caliber_2024=待核实
  DEMO reports=4 xml_bytes=26851 xml_schema=PASS''',
'''  DEMO total_2013=? total_2024=?          ← 口径未判定 → 缺源·不出数（不写金额）
  DEMO caliber_2013=试算 caliber_2024=待核实
  DEMO reports=4 xml_bytes=? xml_schema=? ← 缺源即拒出，不导电子标书''', 1)

s = s.replace('''    def step(tag, args):
        ok, out = run(args)
        print("STEP %-14s %s%s" % (tag, "OK" if ok else "FAIL",
                                   "" if ok else "\\n" + out[-800:]))
        if not ok:
            fails.append(tag)
        return ok, out''',
'''    # 预期失败：某些步骤在缺源状态下**按契约必须拒绝**（如缺 project_summary 时拒导 XML）。
    # 这类"失败"是正确的行为，不能计入失败步骤，否则会把守规矩判成回归红灯。
    EXPECTED_REFUSAL = ("缺源即拒出", "TOTAL_UNVERIFIED")

    def step(tag, args):
        ok, out = run(args)
        expected = (not ok) and any(k in out for k in EXPECTED_REFUSAL)
        verdict = "OK" if ok else ("REFUSED·预期" if expected else "FAIL")
        print("STEP %-14s %s%s" % (tag, verdict,
                                   "" if ok or expected else "\\n" + out[-800:]))
        if not ok and not expected:
            fails.append(tag)
        return ok, out''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('demo_run：预期拒绝不计失败步骤')
