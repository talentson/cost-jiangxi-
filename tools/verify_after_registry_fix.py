# -*- coding: utf-8 -*-
"""验收：01 章号连续+§25 在位、报告_接口.md 三节、导出 manifest、谁还在读派生表。"""
import os, re, json, sqlite3

ROOT = r"D:\dsh\计价软件"
OD = os.path.join(ROOT, "out")

print("== 1) 01 章号序列")
d = open(os.path.join(ROOT, "01-广联达数据格式.md"), encoding="utf-8").read()
heads = re.findall(r"^## (.+)$", d, re.M)
nums = []
for h in heads:
    m = re.match(r"(\d+)\.", h)
    if m:
        nums.append(int(m.group(1)))
print("   正文章数:", len(nums), "序列:", nums)
print("   连续:", nums == list(range(0, len(nums))))
print("   含附录A/B:", "## 附录 A" in d, "## 附录 B" in d)
print("   §25 在位:", "## 25. 工程元数据的两个层级" in d)
print("   旧说法「以单位工程级为准」残留:", d.count("以单位工程级为准"), "处")
print("   §14 第5条在位:", "凡不由这两个脚本生成的表" in d)

print("")
print("== 2) 报告_接口.md")
r = open(os.path.join(OD, "换算与组价", "报告_接口.md"), encoding="utf-8").read()
print("   行数:", len(r.split("\n")))
for kw in ["## 1. `conv_norm_link`", "## 2. `material_swap_pool`", "## 3. 表清理",
           "整表作废", "identity 6283/6283", "sid = 651", "从来不存在"]:
    print("   %-34s %s" % (kw, "✔" if kw in r else "✘ 缺"))
print("   残留 85.30%:", r.count("85.30%"), " 处（应只在撤回说明里）")

print("")
print("== 3) 导出 manifest")
mp = os.path.join(OD, "gld_derived_export", "_manifest.json")
mf = json.load(open(mp, encoding="utf-8"))
print("   表数:", len(mf["tables"]))
print("   行数合计:", sum(v["rows"] for v in mf["tables"].values()))
print("   可再生表:", mf["rebuildable"])
miss = [t for t in mf["tables"] if not os.path.exists(mf["tables"][t]["csv"])]
print("   CSV 缺失:", miss or "无")

print("")
print("== 4) 还有哪些脚本读 gld.sqlite 的派生表")
derived = [t for t in mf["tables"]]
hits = {}
for fn in os.listdir(os.path.join(ROOT, "tools")):
    if not fn.endswith(".py"):
        continue
    p = os.path.join(ROOT, "tools", fn)
    src = open(p, encoding="utf-8", errors="replace").read()
    if "gld.sqlite" not in src:
        continue
    tabs = [t for t in derived if re.search(r"\b%s\b" % re.escape(t), src)]
    if tabs:
        hits[fn] = tabs
for k, v in hits.items():
    print("   %-40s %s" % (k, v))
if not hits:
    print("   无脚本同时引用 gld.sqlite 与派生表")
