# -*- coding: utf-8 -*-
"""③ impact.reason_code 枚举：NOT_CONSUMED / NO_AFTER / NO_BASE / NO_X_ITEM / UNKNOWN。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()

# _impact 加 reason_code
s = s.replace('''def _impact(code, before, after, basis, source, note=None):''',
              '''def _impact(code, before, after, basis, source, note=None, reason_code=None):''', 1)
s = s.replace('''    if note:
        d["note"] = note
    if d["source"] == "unrecorded":''',
'''    if note:
        d["note"] = note
    if d["source"] == "unrecorded":
        # 机器可读的“为什么记不到”，枚举固定，避免文书靠中文关键词分档
        d["reason_code"] = (reason_code
                            or ("NO_AFTER" if after is None
                                else "NO_BASE" if before is None else "UNKNOWN"))''', 1)

# revoke-composition → NO_AFTER
s = s.replace('''                       "engine_recalc（撤销后无子目，after 不成立）", "unrecorded",
                       note="整条组价被删除：after 无子目可算，只记 before 供撤销前对照")''',
'''                       "engine_recalc（撤销后无子目，after 不成立）", "unrecorded",
                       note="整条组价被删除：after 无子目可算，只记 before 供撤销前对照",
                       reason_code="NO_AFTER")''', 1)
# replay-conv → NOT_CONSUMED
s = s.replace('''        _imp = _impact(target, None, None, "n/a（换算未接入单价重算）", "unrecorded",
                       note="重放换算同 apply-conv：仅落实例，金额影响待换算进入单价重算")''',
'''        _imp = _impact(target, None, None, "n/a（换算未接入单价重算）", "unrecorded",
                       note="重放换算同 apply-conv：仅落实例，金额影响待换算进入单价重算",
                       reason_code="NOT_CONSUMED")''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('reason_code 已加（NO_AFTER / NOT_CONSUMED / 自动 NO_BASE）')
