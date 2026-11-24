# Phase 2 Task 1 回执 — 表-01 分段（分部分项 / 技术措施）+ 换算诊断

日期：2026-11-23　状态：**DONE（实现/测试/实测完成；L2 精度仍未达标，按事实报告，不声称通过）**

## 0. 范围与写域

| 项 | 内容 |
|---|---|
| 改 | `tools/qa/recon/scan_corpus.py`、`tools/qa/recon/recon_2004.py` |
| 新增 | `tools/qa/recon/p2t1_conv_diag.py`（只读诊断脚本，可复跑）、`out/qa/recon/p2t1_conv.md`（诊断报告） |
| 测试 | `tests/test_recon_scan_corpus.py`（+2）、`tests/test_recon_recon_2004.py`（+2） |
| 未改 | `pricing.py`、`cli.py`、`web`、`reports`；无 sqlite 写；无安装；无 commit |

## 1. Task A — 表-01 分段（已实现）

`scan_corpus.py` 顺行跟踪章标题：文本只出现在「项目名称」列（金额数字不算文本）且章名
匹配 `第.*章` 或含 `垂直运输/脚手架/模板/超高/大型机械/施工排水/降水/措施` 的行视为章标题，
更新「当前章」；章标题行本身仍不算明细（`t01_rows` 不减）。每条明细行新增
`chapter` / `section` / `name`；`section` 规则：章名含措施关键字 → 技术措施，其余（含空章）→ 分部分项。
`scan_book` 新增 4 字段：`t01_fenbu`、`t01_fenbu_amount`、`t01_cuoshi`、`t01_cuoshi_amount`
（金额 `None` 只跳过求和，仍计入行数）。清单族表-09 行也带 `chapter=""` / `section="分部分项"`，但不计入 t01_*。

**真实语料锚**：`主体（装饰工程）_1c35a09c.xlsx` 的 `第十章 垂直运输` / B10-43（8,821.83）
被正确标为技术措施；L2 明细行由 20 条降为 19 条，与「表-01 合计 170,932.57 − 表-04 直接工程费
162,110.74 = 8,821.83」的口径闭合。

## 2. Task B — L2 只用分部分项（已实现，但精度未达标）

- `build_project(book, profession, *, sections=("分部分项",))`：默认只纳入分部分项；
  `sections=None` 保留全量行（显式对账用）；缺 `section` 字段的旧夹具按分部分项处理。
- `compare_book` 的 `l2_rows_total/priced` 与引擎 A 均改为只取分部分项行（同一过滤函数
  `_rows_for_sections`），`l2_source` 仍是 `t04_a`（源件直接工程费本就不含技术措施）。

**实测命令与输出**：

```
$env:PYTHONIOENCODING='utf-8'
python tools/qa/recon/phase0_gate.py --corpus _tmp/nas_xlsx --out out/qa/recon
→ PHASE0_GATE=PASS   (EXIT=0)

python tools/qa/recon/recon_2004.py --manifest out/qa/recon/corpus.tsv --out out/qa/recon/phase1_2004.md
→ RECON_2004_OK books=20 l2_judgeable=0 l2_pass=0 l2_fail=0
                 l2_low_coverage=12 l2_missing=8 l3_covered=20/20 errors=0
```

**新 L2 覆盖率（按行覆盖 / 金额覆盖）**：**没有任何一本达到 95% 双门禁**，故 0 本判通过，
不声称精度达标。要点：

| 书 | 已价行/总行 | 行覆盖 | 金额覆盖 | 判定 |
|---|---:|---:|---:|---|
| 主体（装饰工程）_72a576e8 | 19/19（已剔除 B10-43） | 100.0% | **51.6%** | 覆盖不足，不判 |
| 2-1，-2地块地下室主体部分(建筑工程)_b0b4ae2b | 34/36 | 94.4% | 64.6% | 覆盖不足，不判 |
| 兴丰丽园18-19#地下室(装饰工程)主体部分_b215 | 9/10 | 90.0% | 未取到 | 未取到 |
| 市政工程_9e47b7e7 | 39/218 | 17.9% | 123.2% | 覆盖不足，不判 |

锚书行覆盖已 100%，但金额覆盖仅 51.6%：19 个编号库内都有候选，可是源件单价是**换算后**
价格（库内基价 B1-4=918.90，源件厚 85/80/63/30… 对应 962.26~2664.27），换算未复算导致
引擎 A 结构性偏小——这正是 Task C 诊断出的 blocker，不是本任务的判红失败。
其余书多为库内无编号，行覆盖不足。两跑 MD/TSV SHA256 逐字节一致
（`E60EE620…C78F4A` / `812C3D43…F433DE7E`）。

## 3. Task C — 换算诊断（只报告，未实现换算）

报告：`out/qa/recon/p2t1_conv.md`；脚本：`tools/qa/recon/p2t1_conv_diag.py`（只读）。

```
CONV_DIAG_OK keyword_rows=153 changed=45 unchanged=25 missing_base=83 ambiguous=0
             families={'厚度调整': 44, '材料替换': 1}
```

- 含 `换为`/`实际厚度`/`厚` 的取费表族行 **153**；相对库内基价已改价 **45**，与基价一致 25，
  库内无编号 83，同号多价歧义 0。
- 按家族：厚度调整 44、材料替换 1、其他 0；按编号 Top：B1-4 23、A7-51 5、A3-66 3、A3-67 3。
- 5 个示例与完整分布见 `out/qa/recon/p2t1_conv.md`。
- Blocker（已写入报告）：`std_conv` 换算记录以 `rec_id`/`sid` 自增序标识（修缮口径册为
  「江西2001序列定额 / 全国统一房屋修缮工程预算定额江西省单位估价表(2000)」，315 行；
  库内另有 2004/2017 册）；`conv_norm_link` 7366 行全 `linked='N'`，reason 明示
  「sid/rec_id 是换算记录自增序，非定额子目ID（§24 反例），禁止 join norm_item」。
  故无法把换算记录挂接到子目复算单价——**不实现换算**。

## 4. 测试（TDD：先红后绿）

```
红（新增 4 条失败：KeyError 'chapter' / build_project 未过滤 B10-43）
python -m pytest tests/test_recon_scan_corpus.py tests/test_recon_recon_2004.py -q --basetemp=...sdd-p2t1-red
→ 4 failed, 23 passed

绿（同样命令，basetemp=...sdd-p2t1）
→ 27 passed

回归（全部 recon 测试）
python -m pytest <tests/test_recon_*.py> -q --basetemp=...sdd-p2t1-reg
→ 100 passed（1 条既有 python-multipart PendingDeprecationWarning）
```

新增用例：合成表-01 章标题分段 + t01_fenbu/cuoshi 金额；无章/清单族行默认分部分项且 None 金额忽略；
`build_project` 默认剔除技术措施、`sections=None` 保留全量；`compare_book` L2 引擎 A 不含 B10-43（8821.83）。

## 5. 观察与边界

1. 分段只认「项目名称」列文本；若某书把章名写进「定额编号」列，当前规则不会识别——留待样本驱动扩展。
2. 金额覆盖 `engine_a / t04_a` 的分母是源件直接工程费（已不含技术措施）；未改 scan_book 的 `t04_a` 口径。
3. 换算行数 153 中 83 本库内无编号，这部分连「改价」都无从判定，报告单列而不猜 0。
4. L2 仍 0 本达标：下一步应先解决换算挂接（需业务方给可挂接规则或人工复核单价），不是调容差。

## 6. 报告路径

- 本回执：`.superpowers/sdd/2026-11-22-engine-precision-phase0/p2t1-report.md`
- 换算诊断：`out/qa/recon/p2t1_conv.md`
- L2 报告：`out/qa/recon/phase1_2004.md`（同目录 `phase1_2004.tsv`）
