# -*- coding: utf-8 -*-
"""cmd_status：可选列缺失时不再 IndexError（新建工程没有 price_grade/caliber/source_* 列）。
只做缺列兜底，不改输出语义。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''    keys = proj.keys()
    if "project_kind" in keys and proj["project_kind"] == "real":
        print("kind=real road=%s price_grade=%s caliber=%s"
              % (proj["road"], proj["price_grade"], proj["caliber"]))
        print("源：settle=%s" % (os.path.basename(proj["source_settle"] or "")))
        print("    audit =%s" % (os.path.basename(proj["source_audit"] or "")))'''
new = '''    keys = proj.keys()

    def _opt(k, dft="—"):
        """可选列兜底：新工程 / 非真实工程没有这些列，缺列不等于错，但不能崩。"""
        if k not in keys or proj[k] is None:
            return dft
        return proj[k]

    if "project_kind" in keys and proj["project_kind"] == "real":
        print("kind=real road=%s price_grade=%s caliber=%s"
              % (_opt("road"), _opt("price_grade"), _opt("caliber")))
        print("源：settle=%s" % (os.path.basename(_opt("source_settle", "")) or "—"))
        print("    audit =%s" % (os.path.basename(_opt("source_audit", "")) or "—"))'''
assert old in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('status 缺列兜底已加')
