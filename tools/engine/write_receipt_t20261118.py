# -*- coding: utf-8 -*-
"""写 T-20261118-001 核对回执（UTF-8 无 BOM）。"""
import io, os
OUT = r"D:\dsh\AI-Agent协同组\调度\outbox\jijiashuju\T-20261118-001-回执.md"
os.makedirs(os.path.dirname(OUT), exist_ok=True)
L = []
A = L.append
A("# T-20261118-001 收口核对回执")
A("")
A("核对时间：2026-11-19 11:18–11:26（任务单截止 2026-11-19 18:00）。**只核对，未改任何源码/测试/文档、未写任何 sqlite、未重排 OCR 队列、未杀进程。**")
A("")
A("## 一、逐项对照表")
A("")
A("| # | 核对项 | 结论 | 证据（路径 / 命令 / 关键数字） |")
A("|---|---|---|---|")
A("| 1 | 官方房建装饰 PDF 是否在原位、字节数是否 60,567,289；是否已有 .ocr.txt | **PASS** | "
  "`D:\\文档\\个人知识库\\sources\\江西造价信息\\files\\外网收集_定额分册\\2017江西省房屋建筑与装饰工程消耗量定额及统一基价表.pdf` "
  "= **60,567,289 字节**，mtime 2026-11-06 08:51:57；同目录 `.ocr.txt` = **1,253,563 字节**，mtime **2026-11-19 01:29:00**；"
  "另有同名 `.ocr.jsonl` 1,822,192 字节（同时间） |")
A("| 2 | OCR 链 `ocr_chain_20261118_0913` 终态 | **FAIL（中断）** | "
  "`.status.txt` 仅 40 字节、只有 `[2026-11-18 09:13:36] round 1 start`，无结束标记；"
  "`_r1.log` 27,885 字节，末行 `[10:39:49] [158/235] 江西省材料价格参考信息2017年第7期.pdf`（**235 个文件只到 158 就停**），日志 mtime 2026-11-18 10:39:49 起未再增长；"
  "`_r1.err.log` **0 字节**（无异常输出） |")
A("| 2b | 与 699 页那本书的关系（补充，不是本项结论） | 待核实→已澄清 | "
  "699 页不是 0913 链跑的，是另一条 watcher 链 `ocr_official_2017_20261118_1045`："
  "`…1045.status.txt` 记 `10:45:12 start fangjian` → `[2026-11-19 01:29:00] end fangjian` → `start jixie` → `[06:34:24] end jixie` → `chain done`；"
  "`…_fangjian.log` 末行 `完成 699/699 页，831529 字符，用时 53027.3s`；`ocr_manifest.json` run_at 2026-11-19T06:34:24，engine `xiaomi-ocr-0:bf16`，dpi 140，248 页（对应机械台班那本） |")
A("| 3 | 当前是否还有 OCR 进程在跑（只报不杀） | **PASS（无残留）** | "
  "2026-11-19 11:17 观测到 `PID 23868 python.exe` = `atlas_ocr.py run`（启动 11:11:00，路径 `D:/工作/engineering-cost/scripts/ocr/atlas_ocr.py`）；"
  "11:18:02 复查该 PID 已退出。watcher `PID 9092`（`watch_official_2017.pid`）亦已退出。"
  "当前 `Get-CimInstance Win32_Process` 只剩 uvicorn（PID 27564/27568，11-19 09:23 起）、两个 pytest（27916/24744，11:17 起）、一个 `pricing_cli.py price`（28260，11:18 起），**无 OCR 进程**，全程未杀任何进程 |")
A("| 4 | 官方「通用安装」「市政」消耗量定额及统一基价表是否已取得 | **FAIL（未取得）** | "
  "已查范围：①`files\\外网收集_定额分册`（仅 4 份 PDF：房建装饰消耗量定额、机械台班、仪器仪表台班、**建筑与装饰/通用安装/市政工程费用定额**）；"
  "②`files` 全树 `*.pdf` 按名称匹配 `安装\\|市政\\|消耗量`（命中 27 条，**无一份 2017 通用安装或市政的消耗量定额/统一基价表**）；③`外部来源`（仅 3 个 csv/json 台账）；④`计价依据表格`（空）。"
  "唯一名称相关的 `2017江西省建筑与装饰、通用安装、市政工程费用定额.pdf` 是**费用定额**，不是消耗量定额/基价表。"
  "**口径声明：2019/2023 征求意见稿（`附件1：2019年《房屋建筑与装饰工程消耗量定额》（征求意见稿）.pdf`、`2019年《市政工程消耗量定额》（征求意见稿）`）、材料价格期刊、`std17_*` OCR 试算库，均不是官方 2017 统一基价，不得替代。** |")
A("| 5 | 库位一致性：std17_* 在哪 | **PASS（无一处指向 gld.sqlite）** | "
  "实查（`mode=ro`）：`out\\sjms_quota.sqlite` → `std17_item` **1,551**／`std17_item_v2` **2,259**／`std17_mech` **460**／`std17_quota` **973**（4 张）；"
  "`out\\gld.sqlite`（15 表）→ `std17_*` **0 张**。"
  "代码侧库常量逐条核对，**11 个 std17 相关模块全部指向 sjms_quota**：`pricing.py:32`、`quota_lib.py:20`、`std17_match.py:18`（`:134` 只读打开）、`build_std17_items_v2.py:21`、`build_std17_mech_items.py:16`、`split_std17_items.py:12`、`ingest_std17_13.py:7,17`、`pricing_2017.py:18`、`backfill_std17_names.py:15`、`measure_coverage.py:13`、`demo_pricing_2017.py:13`。"
  "全仓文本扫描（.py/.md/.json/.yaml/.txt/.csv，排除 out/_tmp/.git/__pycache__）中「同一处既提 std17 又提 gld」共 **7 处**，全部是既有回执 `tools\\_t002_receipt.py:21,22,24,55`（其结论本就是 std17_* 在 sjms_quota、gld 为 0）与本次核对脚本自身，**无一处把 std17_* 指向 gld.sqlite**。"
  "附注：`tools/engine/pricing.py:8` 的「2017 序列在 gld.sqlite 里只有编号与名称」指的是 `gld.norm_item` 的编号/名称，不涉及 `std17_*`，口径不冲突 |")
A("")
A("## 二、三行摘要")
A("")
A("做了什么：按 T-20261118-001 收口核对单做五项只读核对（PDF 在位与字节数、OCR 链终态、当前 OCR 进程、官方安装/市政分册是否取得、std17_* 库位一致性），逐项出 PASS/FAIL 并给证据；未改任何源码/测试/文档，未写库，未重排或重启 OCR，未杀进程。")
A("证据：①PDF 60,567,289 字节 / `.ocr.txt` 1,253,563 字节 @11-19 01:29 → PASS；②`ocr_chain_20261118_0913` 只有 `round 1 start`、日志停在 `[158/235]` 10:39:49、err.log 0 字节 → **中断 FAIL**（699 页由另一条 `ocr_official_2017_20261118_1045` 链完成：699/699 页、`chain done`、manifest 248 页/`xiaomi-ocr-0:bf16`/dpi140）；③11:17 见 PID 23868 `atlas_ocr.py run`，11:18 已自行退出，当前无 OCR 进程 → 无残留；④`files\\外网收集_定额分册` 仅 4 份、`files` 全树按名称命中 27 条均无 2017 安装/市政消耗量定额，**未取得 FAIL**，并声明 2019/2023 征求意见稿、材料价格期刊、`std17_*` 一律不是官方统一基价；⑤`sjms_quota.sqlite` 四表 1,551/2,259/460/973、`gld.sqlite` std17_* 0 张，11 个模块库常量全指 sjms_quota，全仓交叉提法 7 处均为既有回执/核对脚本自身，**无一处错指 → PASS**。")
A("未完成项：① 0913 链中断原因未查（只读核对，未追进程栈/系统日志；该链停在 158/235，err.log 空，属静默终止，建议由负责该链的席位确认是否被人为停止或 OOM）；② 官方 2017 通用安装/市政消耗量定额仍未取得，需另找来源（本次只列已查范围，未扩大外网检索）；③ 本次新增两个只读核对脚本 `tools\\engine\\check_std17_location.py`、`tools\\engine\\check_std17_refs.py`（均为新增文件，未改任何既有文件），如需移出请示下。")
A("")
with io.open(OUT, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(L) + "\n")
print("written", OUT, os.path.getsize(OUT), "bytes; BOM:", open(OUT, "rb").read(3) == b"\xef\xbb\xbf")
