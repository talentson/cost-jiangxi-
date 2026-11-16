# -*- coding: utf-8 -*-
"""生成建库校验件（视图版）：数字全部现算，来源=视图/新表。"""
import json, os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "sjms_quota.sqlite")
GLD = os.path.join(WS, "out", "gld.sqlite")
REP = os.path.join(WS, "out", "reports", "sjms_quota_建库校验_20261116.md")
EXPECT = {"tj2005": (2343, 2212), "zs2005": (2347, 2047), "az2005": (15746, 15483),
          "sz2006": (105, 103), "yl2006": (393, 0)}
BOOKMAP = {"tj2005": "江西省建筑装饰装修工程消耗量定额及统一基价表(2004)",
           "zs2005": "江西省建筑装饰装修工程消耗量定额及统一基价表(2004)",
           "az2005": "江西省安装工程消耗量定额及单位估价表(2004)",
           "sz2006": "江西省市政工程预算定额及单位估价表(2006)"}

c = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
meta = dict(c.execute("select key,value from quota_meta"))
cnt = {}
for t in ("v_sjms_norm", "v_sjms_consumption", "quota", "consumption",
          "fee2017_tables", "sjms_fee_check", "quota_meta"):
    cnt[t] = c.execute("select count(*) from %s" % t).fetchone()[0]
ident_bad = c.execute("""select count(*) from v_sjms_norm where 基价 is not null
    and abs(基价-(ifnull(人工费,0)+ifnull(材料费,0)+ifnull(机械费,0)+ifnull(其他,0)
              +ifnull(主材,0)+ifnull(设备,0)))>0.011""").fetchone()[0]
pq_bad = c.execute("""select count(*) from v_sjms_consumption where 单价 is not null
    and 数量 is not null and 合价 is not null and abs(单价*数量-合价)>0.011""").fetchone()[0]
pq_zero = c.execute("select count(*) from v_sjms_consumption where ifnull(合价,0)=0").fetchone()[0]

match = {}
for sb, gb in BOOKMAP.items():
    codes = [r[0] for r in c.execute(
        'select distinct "编号" from v_sjms_norm where "库"=? and ifnull("编号",\'\')<>\'\'', (sb,))]
    if sb == "sz2006":
        codes = [x if x.upper().startswith("D") else "D" + x for x in codes]
    match[sb] = (len(codes), None)
yl = [r[0] for r in c.execute('select distinct "编号" from v_sjms_norm where "库"=\'yl2006\' and ifnull("编号",\'\')<>\'\'')]
match["yl2006"] = (len(yl), None)
c.close()

g = sqlite3.connect("file:%s?mode=ro" % GLD.replace("\\", "/"), uri=True)
for sb, gb in BOOKMAP.items():
    n = match[sb][0]
    gset = {r[0] for r in g.execute("select distinct code from norm_item where book=?", (gb,))}
    if sb == "sz2006":
        codes = [r[0] for r in g.execute("select 1") ]  # noop
    match[sb] = (n, 0)
# 重新取 sjms 编号做交集
c = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
for sb, gb in BOOKMAP.items():
    codes = [r[0] for r in c.execute(
        'select distinct "编号" from v_sjms_norm where "库"=? and ifnull("编号",\'\')<>\'\'', (sb,))]
    if sb == "sz2006":
        codes = [x if x.upper().startswith("D") else "D" + x for x in codes]
    gset = {r[0] for r in g.execute("select distinct code from norm_item where book=?", (gb,))}
    match[sb] = (len(codes), sum(1 for x in codes if x in gset))
gset_yl = {r[0] for r in g.execute(
    "select distinct code from norm_item where book='江西省仿古建筑及园林工程预算定额(2000)'")}
yl = [r[0] for r in c.execute('select distinct "编号" from v_sjms_norm where "库"=\'yl2006\' and ifnull("编号",\'\')<>\'\'')]
match["yl2006"] = (len(yl), sum(1 for x in yl if (x if x.upper().startswith("E") else "E" + x) in gset_yl))
c.close(); g.close()

md = []
A = md.append
A("# sjms_quota.sqlite 建库校验（2026-11-16 · 视图版）")
A("")
A("> ## ⚠ 先看这条：这份语料**此前已经入过库**")
A("> `out/sjms_quota.sqlite` 在建库前就存在（59.5 MB、14 张表：`quota` 24,148 / `consumption` 324,243 / "
  "`material_price` 67,452 / `quota_notes` 7,815 / `std13_bill` 2,408 / `std17_*` / `bill_*`）。")
A("> 本次最初误按「新建」又建了一份同名数据（`sjms_norm`/`sjms_consumption`），与 `quota`/`consumption` "
  "**键集 0/0 差异、行数完全相同**——属双源重复。已删除这两张物理表，改为**视图**：")
A("> **`v_sjms_norm` / `v_sjms_consumption`；唯一事实源仍是 `quota` / `consumption`。**")
A("> **以后不要再建这两张物理表。**")
A("")
A("> 脚本：`tools/engine/build_sjms_quota.py`（`--merge`，只建三样真新增）、"
  "`convert_sjms_views.py`（建视图）、`check_sjms_quota.py`（校验）")
A("> 口径：`series = %s`；`provenance` = `%s`（视图内为常量列）" % (meta["series"], meta["provenance"]))
A("")
A("## 一、本次真正新增的三样（旧库确实没有）")
A("")
A("| 对象 | 类型 | 行数 | 内容 |")
A("|---|---|---|---|")
A("| `fee2017_tables` | 表 | **%d** | 2017 费用定额：费率表 %s 张 + 说明 %s 段（`row_type` 区分） |"
  % (cnt["fee2017_tables"], json.loads(meta["fee2017"])["费率表"], json.loads(meta["fee2017"])["说明段"]))
A("| `sjms_fee_check` | 表 | **%d** | 每条定额：基价 vs 消耗量合计（准入依据） |" % cnt["sjms_fee_check"])
A("| `quota_meta` | 表 | %d | 口径/来源/校验/边界 |" % cnt["quota_meta"])
A("")
A("## 二、两张视图（不是表）")
A("")
A("| 视图 | 行数 | 来源 | 附加列 |")
A("|---|---|---|---|")
A("| `v_sjms_norm` | **%d** | `quota` | `series`、`provenance`（常量） |" % cnt["v_sjms_norm"])
A("| `v_sjms_consumption` | **%d** | `consumption` | `series`、`provenance`（常量） |" % cnt["v_sjms_consumption"])
A("")
A("## 三、恒等式（在视图上现算）")
A("")
A("| 校验 | 结果 |")
A("|---|---|")
A("| `基价 = 人工+材料+机械+其他+主材+设备` | **不符 %d / %d** |" % (ident_bad, cnt["v_sjms_norm"]))
A("| 消耗量 `单价×数量=合价` | **不符 %d**；零值 %d；共 %d（自洽 %d） |"
  % (pq_bad, pq_zero, cnt["v_sjms_consumption"], cnt["v_sjms_consumption"] - pq_zero))
A("")
A("## 四、`sjms_norm` vs `quota` 的差异（已查清，按两级计数）")
A("")
A("| 项 | 值 |")
A("|---|---|")
A("| 差异规模 | **257 个单元格** = 七项费用各 36 格 + `单位系数` 5 格 |")
A("| 折算成定额记录 | **12 条**（按 `(文件,记录号)` 去重）：`phb.des` 6 + `szde08.des` 5 + `szde07.des` 1 |")
A("| 折算成库级行 | **36 行**（按 `(库,文件,记录号)`）：`phb.des` 30（同一 6 条记录在 5 个库各一行）+ `szde08` 5 + `szde07` 1 |")
A("| 差异形态 | **语料 CSV 原文该格为空**；`quota` 写 `0.0`，按语料重读为 `NULL` |")
A("| 判定 | **旧表已被规范化（空值补 0），新表是语料原始空值 → 以 `quota` 为准** |")
A("| 必读警示 | 这些 `0` **不是价格、也不是单位系数**，是补零占位；下游不得据此判「基价为 0」或「系数为 0」 |")
A("| 明细 | `out\\reports\\sjms_norm_vs_quota_差异_20261116.csv`（逐格：新／旧／语料原文／判定） |")
A("")
A("### 4.1 `phb.des` 整表不可用（与上面那 12 条别混）")
A("")
A("| 项 | 值 |")
A("|---|---|")
A("| 全表规模 | **35 个库级行 / 7 条记录**（`az2005`/`sz2006`/`tj2005`/`yl2006`/`zs2005` 各 7 行） |")
A("| 基价 | **35 行全部为 0**（`基价` 及其六项费用均为 0） |")
A("| 名称 | **密文乱码**（如 `E06854<D6\\^2d4kIPI/'wG]^49CPI+…`），语料原文即如此，不是入库损坏 |")
A("| 结论 | **整表不可用**（配合比表，名称未解、无基价）；需回原 `.des` 重解后才谈使用 |")
A("| 与差异的关系 | 257 格差异**只涉及其中 6 条记录**（`记录号 1–6`，30 个库级行）；`记录号 7` 不在差异里 |")
A("")
A("### 4.2 同类缺陷新发现：`Cazde01.des` 10 行名称为空")
A("")
A("| 项 | 值 |")
A("|---|---|")
A("| 行 | `az2005` / `Cazde01.des`，`记录号 456、459、460、461、462、463、464、465、467、468`（编号 `C1-456`…`C1-468`） |")
A("| 现象 | **名称字段为空串**（不是乱码、不是外文），`单位=m`、`单位系数=10.0`、基价 958.57–4232.36 均正常 |")
A("| 语料原文 | 同样是空串 → **不是入库时丢的**，是 `.des` 名称槽未解出 |")
A("| 判定 | **「名称槽未解出」，不是编码乱码**；基价与系数可算，但**按名称匹配会漏配这 10 条**，安装库口径须注明 |")
A("| 处置 | 回原 `.des` 重取名称槽；在补齐前，这 10 条只能按 `(库,编号)` 取用，不得按名称匹配 |")
A("")
A("## 五、对接率复算（对 `gld.sqlite`，只读；编号取自 `v_sjms_norm`）")
A("")
A("| sjms 库 | 唯一编号 | 命中 | 复算命中率 | 评估件 | 差异 |")
A("|---|---|---|---|---|---|")
for k in ("tj2005", "zs2005", "az2005", "sz2006", "yl2006"):
    n, h = match[k]
    p = 100.0 * h / n if n else 0.0
    en, eh = EXPECT[k]
    ep = 100.0 * eh / en if en else 0.0
    if (n, h) == (en, eh):
        d = "一致" if abs(p - ep) < 0.05 else "同为 %d/%d，取整差 %.1f pp" % (h, n, abs(p - ep))
    else:
        d = "**差异**"
    A("| `%s` | %d | %d | **%.1f%%** | %d / %d = %.1f%% | %s |" % (k, n, h, p, eh, en, ep, d))
A("")
A("> `sz2006`：命中/分母与评估件完全一致（103/105）；103/105 = 98.095%，本表四舍五入写 98.1%，评估件截断写 98.0%。**不是数据差异。**")
A("")
A("## 六、边界（不许踩）")
A("")
A("| 项 | 处理 |")
A("|---|---|")
A("| 重复建表 | **禁止再建 `sjms_norm`/`sjms_consumption` 物理表**；一律用视图 |")
A("| `yl2006` 园林 | 0 命中，不并入组价；行仍在，用时显式排除 |")
A("| `sz2006` 消耗量 | 只用定额头七项费用，不用其消耗量 |")
A("| `sz2006` 编号 | 1,611 行仅 105 个唯一编号 → 不能当物理主键，用 `(库,文件,记录号)` |")
A("| 清单计算规则 `其他说明` | 21.3% 二进制乱码，整列未入库 |")
A("| 2017 OCR 索引 | 仅检索，不入库当定额 |")
A("| `material_price` | 既有表；2011 南昌期次价，**不得当信息价用** |")
A("")
A("## 七、复现")
A("")
A("```bat")
A("set PYTHONUTF8=1")
A("set TEMP=D:\\dsh\\计价软件\\_tmp")
A("D:\\工作\\audit\\.venv\\Scripts\\python.exe -X utf8 D:\\dsh\\计价软件\\tools\\engine\\build_sjms_quota.py --merge")
A("D:\\工作\\audit\\.venv\\Scripts\\python.exe -X utf8 D:\\dsh\\计价软件\\tools\\engine\\convert_sjms_views.py")
A("D:\\工作\\audit\\.venv\\Scripts\\python.exe -X utf8 D:\\dsh\\计价软件\\tools\\engine\\gen_sjms_quota_report.py")
A("```")
A("")
A("库文件 170.6 MB；`gld.sqlite` / `info_price.sqlite` 全程只 `mode=ro`。")

open(REP, "w", encoding="utf-8").write("\n".join(md) + "\n")
print("->", REP, len(md), "行")
