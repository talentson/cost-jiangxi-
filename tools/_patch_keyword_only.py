# -*- coding: utf-8 -*-
"""build() 改 keyword-only + 全部调用点改关键字传参（位置参数在这函数上只有风险）。"""
import io
import os

WS = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(WS)

def rw(rel, pairs):
    p = os.path.join(WS, rel)
    s = io.open(p, encoding="utf-8").read()
    n = 0
    for old, new in pairs:
        if old in s:
            s = s.replace(old, new)
            n += 1
    io.open(p, "w", encoding="utf-8", newline="\n").write(s)
    print("%-46s 替换 %d 处" % (rel, n))

rw(r"tools\reports\gen_material_diff.py", [
    ("def build(db, ver, period, ip, city, scopes, price_basis=\"ex_tax\"):",
     "def build(*, db, ver, period, ip, city, scopes, price_basis=\"ex_tax\"):"),
    ("    plan = build(db, ver, p, ip, city, scopes, price_basis)",
     "    plan = build(db=db, ver=ver, period=p, ip=ip, city=city, scopes=scopes,\n"
     "                 price_basis=price_basis)"),
])

rw(r"tools\selftest_info_price_contract.py", [
    ('GMD.build(os.path.join(proj, "project.db"), "v2", PERIOD, ip, CITY, ("CITY", "PROVINCE"), "ex_tax")',
     'GMD.build(db=os.path.join(proj, "project.db"), ver="v2", period=PERIOD, ip=ip,\n'
     '              city=CITY, scopes=("CITY", "PROVINCE"), price_basis="ex_tax")'),
])

rw(r"tools\selftest_info_price_2023.py", [
    ('GMD.build(os.path.join(proj, "project.db"), "v2", PERIOD, ip, CITY)',
     'GMD.build(db=os.path.join(proj, "project.db"), ver="v2", period=PERIOD,\n'
     '              ip=ip, city=CITY, scopes=("CITY", "PROVINCE"))'),
])

rw(r"tools\selftest_info_price_2021.py", [
    ('GMD.build(os.path.join(PROJ, "project.db"), "v2", PERIOD, ip, CITY, ("CITY", "PROVINCE"))',
     'GMD.build(db=os.path.join(PROJ, "project.db"), ver="v2", period=PERIOD,\n'
     '              ip=ip, city=CITY, scopes=("CITY", "PROVINCE"))'),
    ('GMD.build(os.path.join(PROJ, "project.db"), "v2", PERIOD, ip, CITY, ("PROVINCE",), "ex_tax")',
     'GMD.build(db=os.path.join(PROJ, "project.db"), ver="v2", period=PERIOD,\n'
     '              ip=ip, city=CITY, scopes=("PROVINCE",), price_basis="ex_tax")'),
])

rw(r"tools\selftest_info_price.py", [
    ('GMD.build(os.path.join(proj, "project.db"), "v2", "2022-05", ip)',
     'GMD.build(db=os.path.join(proj, "project.db"), ver="v2", period="2022-05",\n'
     '              ip=ip, city=None, scopes=("CITY", "PROVINCE"))'),
    ('GMD.build(os.path.join(proj, "project.db"), "v2", "2022-07", ip)',
     'GMD.build(db=os.path.join(proj, "project.db"), ver="v2", period="2022-07",\n'
     '              ip=ip, city=None, scopes=("CITY", "PROVINCE"))'),
    ('GMD.build(os.path.join(proj, "project.db"), "v2", None, ip)',
     'GMD.build(db=os.path.join(proj, "project.db"), ver="v2", period=None,\n'
     '              ip=ip, city=None, scopes=("CITY", "PROVINCE"))'),
])

rw(r"tools\report_5nums.py", [
    ('G.build(DB, "v2", "2021-06", ip, "景德镇", ("CITY", "PROVINCE"))',
     'G.build(db=DB, ver="v2", period="2021-06", ip=ip, city="景德镇",\n'
     '        scopes=("CITY", "PROVINCE"))'),
])

rw(r"tools\gate_5nums.py", [
    ('G.build(os.path.join(PROJ, "project.db"), "v2", PERIOD, ip, CITY,\n'
     '               ("CITY", "PROVINCE"))',
     'G.build(db=os.path.join(PROJ, "project.db"), ver="v2", period=PERIOD,\n'
     '               ip=ip, city=CITY, scopes=("CITY", "PROVINCE"))'),
])

rw(r"tools\debug_build.py", [
    ('G.build(DB, "v2", "2021-06", ip, "景德镇", ("CITY", "PROVINCE"))',
     'G.build(db=DB, ver="v2", period="2021-06", ip=ip, city="景德镇",\n'
     '        scopes=("CITY", "PROVINCE"))'),
])
print("done")
