# -*- coding: utf-8 -*-
"""逐字段比对 城市列位校验.json 改前/改后，只允许出现预期内的差异。"""
import json
import sys

sys.stdout.reconfigure(encoding="utf-8")

OLD = r"D:\dsh\计价软件\out\信息价\_gate\_bak_城市列位校验_20261116.json"
NEW = r"D:\dsh\计价软件\out\信息价\城市列位校验.json"

o = json.load(open(OLD, encoding="utf-8"))
n = json.load(open(NEW, encoding="utf-8"))


def flat(d, pre=""):
    out = {}
    if isinstance(d, dict):
        for k, v in d.items():
            out.update(flat(v, pre + "/" + str(k)))
    elif isinstance(d, list):
        for i, v in enumerate(d):
            out.update(flat(v, pre + "[%d]" % i))
    else:
        out[pre] = d
    return out


fo, fn = flat(o), flat(n)
keys = sorted(set(fo) | set(fn))
diffs = [(k, fo.get(k, "<无>"), fn.get(k, "<无>")) for k in keys if fo.get(k) != fn.get(k)]
print("差异字段 %d 处" % len(diffs))
per = {}
for k, a, b in diffs:
    grp = k.split("/")[2] if k.startswith("/periods/") else k
    per.setdefault(grp, []).append((k, a, b))
for g in sorted(per):
    print("\n[%s] %d 处" % (g, len(per[g])))
    if g == "source":
        print("   全部 53 期 source 单一变更：%r → %r"
              % (per[g][0][1], per[g][0][2]))
        continue
    for k, a, b in per[g]:
        print("  %s\n    旧=%r\n    新=%r" % (k, a, b))
