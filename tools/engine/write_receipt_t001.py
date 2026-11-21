# -*- coding: utf-8 -*-
"""写回执（UTF-8 无 BOM，三行）。"""
import io, os
OUT = r"D:\dsh\AI-Agent协同组\调度\outbox\jijiashuju\T-20261117-001-回执.md"
os.makedirs(os.path.dirname(OUT), exist_ok=True)
lines = [
"做了什么：按 T-20261117-001 只读盘点 NAS（\\\\DXP4800-3B0F\\personal_folder\\工作空间）的含表-09 计价书并整理金样本清单；**实际完成时间 2026-11-19 11:25（任务单截止 11-17 18:00 已过期，任务单原文未改）**。盘到计价书容器 921 个（GBQ4 332／GZB4 312／GBQ6 227／GBQ5 11／GSP 39）、Excel 导出件 42,168 个，按「名称含计价词／与计价书同目录」收窄到候选 4,572 个，逐个判定含表-09 命中 55 个，再全部转换并调用 extract_nas_pairs 只读抽取。",
"证据：金样本清单 `D:\\dsh\\计价软件\\out\\nas_table09_gold_inventory.md` ＋ 明细 `D:\\dsh\\计价软件\\out\\nas_table09_gold_inventory.csv`（55 行）。统计：可抽出配对 **30 个件／817 条配对**（去重 790，覆盖清单 518／定额 261），其中 **真正新增（不在已有 806 条内）93 条**（昌飞嘉园一户一表 71、铝合金隔断吊顶 14、天然气舱不发火地面 8）；有表-09 但当前抽取器格式不支持 **15 件**（`表-09 综合单价分析表`／`(3)分部分项…`／`附表-08…（全费）`、三段式定额号 `4-2-87`）；字节误命中 6；转换失败 4。专业分布（可抽出）：装饰 12／建筑 8／土建 5／市政 1／安装 1 等。未改任何既有源码或测试，未覆盖 `out\\bill_quota_map_nas.csv`（mtime 仍 11-17 12:29）与 `out\\quota_match_eval_rates.csv`（11-16 19:07），未写 `out\\gld.sqlite`，未动 `D:\\工作\\audit`，未打印任何 key。**并发提示**：`tools/engine/extract_nas_pairs.py`（17,942→18,202 字节）与 `attach_quotas.py` 在本单抽取窗口内（11-19 11:09–11:12）被其他进程改动，非本单所为（本单只 import 未写；同目录同时存在 312/313 两个 .pyc，说明另有 Python 3.13 席位在跑）；用改动后版本复跑，新增配对仍为 93 条，结论稳定。",
"未完成项：① 37,596 个 Excel 未做表-09 扫描（已被名称/目录过滤排除，多为工程量计算书、签证单、汇总表；全量重扫预计约 2 小时）；② 921 个 GBQ/GZB 容器未判定是否含表-09（GSP 加密，需广联达或专用解密，本单不尝试破解）；③ 15 个「有表-09 但格式不支持」的件需扩抽取器（省表名变体、老版式无定额行、2019 后新版式三段式定额号），本单按约束不改源码，清单已逐件列在 CSV 的 `表09工作表名` 列；④ 新增的 6 个只读分析脚本（tools/engine/nas_scan.py、nas_scan_xls.py、nas_xls_filter.py、xls_t09_scan.py、nas_gold_extract.py、nas_gold_summary.py 及诊断两个）为新增文件，未改任何既有文件，如需移出请指示。",
]
with io.open(OUT, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(lines) + "\n")
raw = open(OUT, "rb").read(3)
print("written", OUT, len(open(OUT, 'rb').read()), "bytes; BOM:", raw == b"\xef\xbb\xbf")
