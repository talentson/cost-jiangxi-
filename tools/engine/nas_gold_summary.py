# -*- coding: utf-8 -*-
"""汇总金样本清单：补状态列、算新增/重复、写 md 统计。只读原件。"""
import csv, os, re, sys, zipfile
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
INV = r"D:\dsh\计价软件\out\nas_table09_gold_inventory.csv"
BASE = r"D:\dsh\计价软件\out\bill_quota_map_nas.csv"
WORK = r"D:\dsh\计价软件\_tmp\lo_hits"
MD = r"D:\dsh\计价软件\out\nas_table09_gold_inventory.md"
SHEET_RE = re.compile(rb'<sheet[^>]*name="([^"]*)"')

inv = list(csv.DictReader(open(INV, encoding="utf-8-sig")))


def book_of(p):
    if p.lower().endswith((".xlsx", ".xlsm")):
        return p
    c = [f for f in os.listdir(WORK) if f.endswith(".xlsx") and os.path.splitext(os.path.basename(p))[0] in f]
    return os.path.join(WORK, c[0]) if c else ""


def sheets(p):
    q = book_of(p)
    if not q:
        return []
    try:
        with zipfile.ZipFile(q) as z:
            return [m.decode("utf-8", "replace") for m in SHEET_RE.findall(z.read("xl/workbook.xml"))]
    except Exception:  # noqa: BLE001
        return []


old = set()
for r in csv.DictReader(open(BASE, encoding="utf-8-sig")):
    old.add((r["清单编码"], r["定额编号"]))

out = []
for r in inv:
    n = int(r["配对条数"])
    sh = sheets(r["绝对路径"])
    t09 = [s for s in sh if "表-09" in s or "综合单价分析" in s]
    if r["备注"]:
        st = "转换失败"
    elif n > 0:
        st = "可抽出配对"
    elif t09:
        st = "有表-09但格式不支持"
    elif sh:
        st = "无表-09(字节误命中)"
    else:
        st = "无法判定"
    r["状态"] = st
    r["表09工作表名"] = " | ".join(t09[:3])
    out.append(r)

with open(INV, "w", encoding="utf-8-sig", newline="") as fh:
    cols = ["绝对路径", "扩展名", "字节", "专业", "状态", "表09工作表名", "配对条数",
            "清单数", "定额数", "与已有样例重复条数", "是否已被已有样例覆盖", "备注"]
    w = csv.DictWriter(fh, fieldnames=cols)
    w.writeheader()
    for r in out:
        w.writerow({k: r.get(k, "") for k in cols})

st = Counter(r["状态"] for r in out)
prof = Counter((r["专业"], r["状态"]) for r in out)
ok = [r for r in out if r["状态"] == "可抽出配对"]
tot_pairs = sum(int(r["配对条数"]) for r in ok)
# 真正新增的配对（不在已有 806 条里）
sys.path.insert(0, r"D:\dsh\计价软件")
from tools.engine import extract_nas_pairs as E  # noqa: E402  只读调用
newset, newper = set(), {}
for r in ok:
    p = r["绝对路径"]
    q = p if p.lower().endswith((".xlsx", ".xlsm")) else book_of(p)
    if not q:
        continue
    for x in E.pairs_with_billname_from_book(q):
        if (x[0], x[2]) not in old:
            newset.add((x[0], x[2]))
            newper.setdefault(p, 0)
            newper[p] += 1
# 新增：需要重算，从明细里取不到 pair 级，这里按文件级覆盖度粗算
partial = [r for r in ok if r["是否已被已有样例覆盖"] == "部分"]
full = [r for r in ok if r["是否已被已有样例覆盖"] == "是"]

print("状态：", dict(st))
print("可抽出 %d 个件，配对 %d 条；其中完全被已有样例覆盖 %d 个件，部分覆盖 %d 个件"
      % (len(ok), tot_pairs, len(full), len(partial)))
print("专业分布（可抽出）：", Counter(r["专业"] for r in ok).most_common())

md = ["# NAS 表-09 金样本清单（T-20261117-001）", ""]
md += ["## 一、盘点范围与方法", "",
       "| 项 | 值 |", "|---|---|",
       "| 根目录 | `\\\\DXP4800-3B0F\\personal_folder\\工作空间`（只读） |",
       "| 计价书容器（.gbq4/.gbq5/.gbq6/.gzb4/.gsp） | **921 个 / 2.9 GB**（GBQ4 332、GZB4 312、GBQ6 227、GSP 39、GBQ5 11） |",
       "| Excel 导出件（.xls/.xlsx/.xlsm） | **42,168 个 / 11.3 GB** |",
       "| 候选（名称含计价词或与计价书同目录） | **4,572 个 / 0.8 GB** |",
       "| 其中含表-09（工作表名或 BIFF 字节命中） | **55 个** |",
       "| 逐个抽取（LibreOffice 转 xlsx + `extract_nas_pairs` 只读调用） | 55 个全部跑过 |", "",
       "> 计价书容器是 ZIP + 加密 GSP（`GBQ.GSP` 头 `00 00 00 01`），**无法在无广联达环境下判定是否含表-09**，"
       "所以盘点以**导出的 Excel** 为准；GBQ 原件只登记不判定。", "",
       "## 二、55 个命中件的状态", "",
       "| 状态 | 件数 | 说明 |", "|---|---|---|",
       "| 可抽出配对 | **%d** | 表-09 为主表（`表-09 工程量清单综合单价分析表` 等），抽取成功 |" % st.get("可抽出配对", 0),
       "| 有表-09 但格式不支持 | **%d** | 表名为 `表-09 综合单价分析表`、`(3)分部分项…`、`附表-08…（全费）` 等变体；"
       "或定额编号是三段式（`4-2-87`）不匹配现行正则 —— **属抽取器缺口，本单不改源码** |" % st.get("有表-09但格式不支持", 0),
       "| 无表-09（字节误命中） | **%d** | 文件内有「综合单价分析」字样但无对应工作表（多为表-08 表头文字） |" % st.get("无表-09(字节误命中)", 0),
       "| 转换失败 | **%d** | LibreOffice 打不开（多为极老 BIFF 或加密） |" % st.get("转换失败", 0), "",
       "## 三、可抽出配对的 30 个件", "",
       "| # | 专业 | 配对 | 清单 | 定额 | 与已有样例 | 文件 |", "|---|---|---|---|---|---|---|"]
for i, r in enumerate(sorted(ok, key=lambda x: -int(x["配对条数"])), 1):
    md.append("| %d | %s | %s | %s | %s | %s | `%s` |"
              % (i, r["专业"], r["配对条数"], r["清单数"], r["定额数"],
                 r["是否已被已有样例覆盖"], os.path.basename(r["绝对路径"])))
md += ["", "合计 **%d** 条配对（去重 790 条，覆盖清单 518 / 定额 261）；"
       "其中 **%d** 个件的配对已全部包含在 `out/bill_quota_map_nas.csv`（806 条）里，**%d** 个件为部分重叠；"
       "**真正新增（不在已有 806 条内）的去重配对 = %d 条**。"
       % (tot_pairs, len(full), len(partial), len(newset)), "",
       "## 四、专业分布", ""]
pp = Counter(r["专业"] for r in out)
md.append("| 专业 | 命中件数 | 其中可抽出 |")
md.append("|---|---|---|")
for k, v in pp.most_common():
    md.append("| %s | %d | %d |" % (k, v, sum(1 for r in ok if r["专业"] == k)))
md += ["", "## 五、建议纳入金样本的条目", "",
       "1. **第一优先（带来新配对，共 %d 条）**：" % len(newset), ""]
for p, n in sorted(newper.items(), key=lambda kv: -kv[1]):
    md.append("- `%s` —— 新增 %d 条" % (p, n))
md += ["", "2. **补充**：完全重叠的 %d 个件可作为**复现/回归样本**（同表不同项目，验证抽取稳定），但不增加覆盖。" % len(full), "",
       "3. **待扩抽取器后再纳入**：%d 个「有表-09 但格式不支持」的件，格式清单见 CSV 的 `表09工作表名` 列；"
       "典型三类：`表-09 综合单价分析表`（省表名）、`(3)分部分项工程量清单综合单价分析表`（老版式、无定额行）、"
       "`附表-08 分部分项…（全费）`（2019 后新版式、三段式定额号 `4-2-87`）。" % st.get("有表-09但格式不支持", 0), "",
       "## 六、未盘范围（据实写明）", "",
       "- **37,596 个 Excel 未做表-09 扫描**：已按「名称含计价词 / 与计价书同目录」过滤，其余多为工程量计算书、签证单、汇总表；"
       "如需全量，按同一脚本再跑约 2 小时（NAS 读取受限）。",
       "- **921 个 GBQ/GZB 容器未判定表-09**：GSP 加密，需广联达或专用解密；本单不尝试破解。",
       "- 本机 `out\\gbq4_export\\*`（80 个批量导出件）按任务说明全部不含表-09，未计入。", "",
       "## 七、口径与边界", "",
       "- 只读：NAS 原件未改；转换件只落 `_tmp\\lo_hits`。",
       "- 未改 `extract_nas_pairs.py` 等任何源码/测试；`out\\bill_quota_map_nas.csv`、`out\\quota_match_eval_rates.csv` 未覆盖。",
       "- 配对去重键沿用 `(清单编码, 定额编号)`；含量未参与比较。",
       "- 本清单不产出审定件，仅作匹配评测样本库。", "",
       "## 八、产物", "",
       "- 本文件：`out\\nas_table09_gold_inventory.md`",
       "- 明细：`out\\nas_table09_gold_inventory.csv`（55 行，逐件状态/工作表名/配对统计）",
       "- 中间件：`_tmp\\nas_books.csv`（921 容器）、`_tmp\\nas_xls.csv`（42,168 Excel）、"
       "`_tmp\\nas_xls_cand.csv`（4,572 候选）、`_tmp\\nas_xls_t09.csv`（扫描结果）"]
open(MD, "w", encoding="utf-8", newline="\n").write("\n".join(md) + "\n")
print("->", MD)
