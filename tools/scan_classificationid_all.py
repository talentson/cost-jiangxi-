# -*- coding: utf-8 -*-
"""全量扫 85 个真实工程：ClassificationID / 江西13清单规范 / BQAccordingAs / AccordingAs
出现在哪个容器条目、取什么值。回答：文件级那条到底是什么、装在哪。"""
import os, zipfile, re
from collections import Counter, defaultdict

BASE = r"D:\dsh\计价软件\samples\GBQ样本"
files = [f for f in os.listdir(BASE) if f.upper().endswith((".GBQ4", ".GBQ6", ".GBQ7"))]
print("样本数:", len(files))

stat_cls = Counter()        # (ext, entry, value) -> n
stat_bq = Counter()         # (ext, BQAccordingAs) -> n
stat_norm = Counter()       # (ext, AccordingAs) -> n
stat_13 = Counter()         # (ext, entry) -> n  含「江西13清单规范」
per_file_layers = defaultdict(list)   # 文件 -> [(entry, ClassificationID)]

for f in sorted(files):
    p = os.path.join(BASE, f)
    ext = os.path.splitext(f)[1].upper()
    try:
        z = zipfile.ZipFile(p)
    except Exception as e:
        print("  !! 打不开", f, e); continue
    with z:
        # 归档注释
        try:
            cm = z.comment.decode("gbk", errors="replace")
        except Exception:
            cm = ""
        for line in cm.splitlines():
            if line.startswith("BQAccordingAs="):
                stat_bq[(ext, line.split("=", 1)[1].strip())] += 1
            elif line.startswith("AccordingAs="):
                stat_norm[(ext, line.split("=", 1)[1].strip())] += 1
        for nm in z.namelist():
            if nm.lower().endswith((".gsp", ".dat", ".zip", ".bin", ".jpg", ".png")):
                continue
            try:
                t = z.read(nm).decode("gbk", errors="replace")
            except Exception:
                continue
            if "江西13清单规范" in t:
                stat_13[(ext, nm)] += 1
            for m in re.finditer(r"ClassificationID=([^\r\n]+)", t):
                v = m.group(1).strip()
                stat_cls[(ext, nm, v)] += 1
                per_file_layers[f].append((nm, v))

print("")
print("== A) ClassificationID 分布（ext, 条目, 值）")
for k, n in stat_cls.most_common():
    print("   %-7s %-34s %-28s %d" % (k[0], k[1], k[2], n))
print("")
print("== B) 归档注释 BQAccordingAs（清单轴）")
for k, n in stat_bq.most_common():
    print("   %-7s %-60s %d" % (k[0], k[1], n))
print("")
print("== C) 归档注释 AccordingAs（定额轴）")
for k, n in stat_norm.most_common():
    print("   %-7s %-70s %d" % (k[0], k[1], n))
print("")
print("== D) 「江西13清单规范」出现位置")
for k, n in stat_13.most_common():
    print("   %-7s %-34s %d" % (k[0], k[1], n))
print("")
print("== E) 同一文件里 ClassificationID 是否只有一种值")
multi = {f: v for f, v in per_file_layers.items() if len(set(x[1] for x in v)) > 1}
print("   含 ClassificationID 的文件:", len(per_file_layers), " 多值文件:", len(multi))
for f, v in list(multi.items())[:3]:
    print("   ", f[:50], Counter(x[1] for x in v))
