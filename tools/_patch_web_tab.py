# -*- coding: utf-8 -*-
"""给 Web UI 的 tab 切换加 defects 钩子（幂等，按行插入，保留原编码）。"""
p = r"D:\dsh\计价软件\tools\web\static\index.html"
s = open(p, encoding="utf-8").read().splitlines()
out = []
inserted = False
for line in s:
    out.append(line)
    if 'dataset.tab==="unit24"' in line and "loadUnit24()" in line:
        if 'dataset.tab==="defects"' not in "\n".join(s):
            out.append('     if(b.dataset.tab==="defects") loadDefects();')
            inserted = True
open(p, "w", encoding="utf-8", newline="").write("\n".join(out) + "\n")
print("inserted:", inserted)
for i, l in enumerate(out, 1):
    if "defects" in l:
        print(i, l.strip()[:100])
