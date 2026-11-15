# -*- coding: utf-8 -*-
"""参考件基线自测：白改黑 30 本 / 139 sheet 的解析器判定必须与登记一致。

跑法：python tools/engine/selftest_reference_baseline.py
退出码 0=PASS。
"""
import json
import sys

sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\out\参考表格样式基线_20261115.json"

# sheet 名 → 期望判定（"n/a" 表示非计价表，登记为未知是正确行为）
EXPECT = {
    "【费1】单位工程审核对比表": "未知",          # 审核对比表：由 template_adapter(fei1) 处理，不是计价明细
    "【分部1】分部分项与可计量清单对比表": "清单-分部分项",
    "【措施1】措施项目审核对比表": "未知",
    "【其他1】其他项目审核对比表": "其他项目",
    "【人材机2】人材机审核对比表": "人材机",
    "【单项1】单项工程审核对比表": "未知",
    "【封面1】工程审核书封面": "未知",
    "【封面2】工程审核书签署页": "未知",
    "【封面3】审核签署表": "未知",
    "【项1】工程审核汇总对比表": "汇总",
    "表-04 单位工程招标控制价汇总表": "汇总",
    "表-08 分部分项工程和单价措施项目清单与计价表": "清单-分部分项+单价措施",
    "表-11 总价措施项目清单与计价表": "清单-总价措施",
    "表-12 其他项目清单与计价汇总表": "其他项目",
    "表-13 规费、税金项目清单与计价表": "规费税金",
    "表-03 单项工程招标控制价汇总表": "汇总",
    "表-02 建设项目招标控制价汇总表": "汇总",
    "表-09 人材机价差汇总表": "人材机",
    "扉-2 招标控制价扉页": "未知",
}

records = json.load(open(P, encoding="utf-8"))
fails, seen = [], {}
for r in records:
    if "sheet" not in r:
        fails.append(("读文件失败", r.get("file"), r.get("error")))
        continue
    name = r["sheet"]
    kind = r["kind"]
    kind_val = kind[0] if isinstance(kind, (list, tuple)) else kind
    seen.setdefault(name, set()).add(kind_val)
    want = EXPECT.get(name)
    if want is None:
        fails.append(("未登记的新 sheet", name, kind_val))
    elif kind_val != want:
        fails.append(("判定漂移", name, f"got={kind_val} want={want}"))

print("workbooks:", len({r.get("file") for r in records if "file" in r}), "sheets:", len(records))
print("distinct sheet names:", len(seen))
for name, kinds in sorted(seen.items()):
    print("  %-46s %s" % (name, sorted(kinds)))

if fails:
    print("\nFAIL:")
    for f in fails[:20]:
        print("  ", f)
    print("RESULT=FAIL", len(fails))
    sys.exit(1)
print("\nRESULT=PASS 判据 %d 条（sheet 名 %d 类）" % (len(records), len(EXPECT)))
