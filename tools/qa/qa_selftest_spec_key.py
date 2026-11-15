# -*- coding: utf-8 -*-
"""spec_key 归一 反向门禁自测（计价测试 2026-11-13，Chief 派）。

直接 exec 数据侧 `tools/info_price/u12_spec_normalize.py` 的模块前缀（截到建库之前），
用它**自己的** normalize() 跑用例——不另写实现，否则测的是我又不是它。

判据：
  必须合并（写法差异）：同一物理规格的不同写法 → 同 key  ✅
  必须不合并（实质属性）：包装形态/型号/执行标准不同 → 不同 key ❌合并即"假合并"
另附活库检查：按 spec_key 分组，若组内 spec_note 出现多值 → 假合并。
"""
import io, re, sys, sqlite3, collections, os

SRC = r"D:\dsh\计价软件\tools\info_price\u12_spec_normalize.py"
src = io.open(SRC, encoding="utf-8").read()
cut = src.index("con = sqlite3.connect(")
ns = {}
exec(compile(src[:cut], SRC, "exec"), ns)
normalize = ns["normalize"]

MUST_MERGE = [
    ("240*115*53", "240×115x53", "红机砖 乘号三种写法"),
    ("660 × 1000", "660× 1000", "蛇皮袋 空格位置"),
    ("190*190*90", "190x190x90", "页岩多孔砖 x/*"),
    ("1000x400×200", "1000*400*200", "砼侧石 混写"),
    ("PO42.5（袋装）", "PO42.5(袋装)", "全角/半角括号"),
    ("3.0mm", "3.0 mm", "mm 前后空格"),
    ("3.0 MM", "3.0", "mm 大小写与省略"),
]
MUST_NOT_MERGE = [
    ("PO42.5(散装)", "PO42.5(袋装)", "水泥 散装 vs 袋装"),
    ("QTZ80(TC5013)", "QTZ80(TC5610)", "塔吊 臂长型号"),
    ("QTZ80(TC5013)", "QTZ80(TC6010)", "塔吊 臂长型号"),
    ("3.0mm", "3.0mm（国标）", "执行标准 国标 vs 非标"),
    ("240*115*53", "240*115*90", "砖 厚度不同"),
    ("DN100", "DN300", "管径不同"),
]
fail = 0
print("== 必须合并（写法差异）==")
for a, b, why in MUST_MERGE:
    ka = normalize(a)[0]; kb = normalize(b)[0]
    ok = (ka == kb)
    print(f"  [{'PASS' if ok else 'FAIL'}] {why:<22} '{a}'→'{ka}'  '{b}'→'{kb}'")
    fail += (not ok)
print("== 必须不合并（实质属性）==")
for a, b, why in MUST_NOT_MERGE:
    ka = normalize(a)[0]; kb = normalize(b)[0]
    ok = (ka != kb)
    print(f"  [{'PASS' if ok else 'FAIL'}] {why:<22} '{a}'→'{ka}'  '{b}'→'{kb}'")
    fail += (not ok)

# 活库假合并检查
DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
con = sqlite3.connect(DB, uri=True)
g = collections.defaultdict(lambda: collections.defaultdict(set))
for nm, sp, note, un, ct in con.execute(
        "select name, ifnull(spec_key,''), ifnull(spec_note,''), ifnull(unit_norm,''), city "
        "from info_price where issue='2021-06' and price>0 and ifnull(spec_key,'')<>''"):
    g[(nm, sp, un, ct)][note].add(nm)
bad = {k: v for k, v in g.items() if len([x for x in v if x]) > 1}
print(f"\n== 活库假合并检查（2021-06）：spec_key 组 {len(g)} 个，组内 spec_note 多值 = {len(bad)} ==")
for k, v in list(bad.items())[:5]:
    print("   ", k[0][:16], "|", k[1][:20], "|", k[3], "| notes:", [x for x in v if x])
    fail += 1

print(f"\nSPEC_KEY_SELFTEST={'PASS' if fail == 0 else 'FAIL'} 项={len(MUST_MERGE)+len(MUST_NOT_MERGE)+len(bad)} 失败={fail}")
sys.exit(0 if fail == 0 else 1)
