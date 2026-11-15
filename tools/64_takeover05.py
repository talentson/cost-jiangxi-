# -*- coding: utf-8 -*-
"""接手 05 文档：清掉 2 个 NUL 字节（导致被判定 binary、编辑工具拒绝），并替换抬头为数据侧维护。"""
import io, re

P = r"D:\dsh\计价软件\05-数据底座与三库关系.md"
t = io.open(P, encoding='utf-8').read()
n_nul = t.count('\x00')
t = t.replace('\x00', '')
print('清除 NUL', n_nul, '个；当前长度', len(t))

old_head = t.split('\n', 6)
new = '''# 数据底座与三库关系（写者：计价数据 Bot；自 2026-11-07 起由数据侧接手维护，正文沿用引擎原稿）

日期：2026-11-07　依据：Chief 归口裁决（`gld.sqlite` 索引层唯一事实源；`jiangxi.sqlite` 降为 sjms 明文数值＋编号链接参考；
`jiangxi_bq.db` 作清单特征/RPT 参考）

> **文档分工（Chief 2026-11-07 定死）**：`01-广联达数据格式.md` 由计价数据独占写、引擎只读；`02-计算引擎规格.md` 由引擎独占写、数据只读；
> 本文件 `05` 归计价数据维护。§1–§10 为引擎原稿，数据侧接手后只做增补与纠错，不改写其结论，改动处标日期与理由。

> 旧文件 `out\\数据底座说明.md` 已降为指针（内容并入本文件，避免同一事实两个来源）。

**一句话**：条数/编号/名称/偏移只引 `gld.sqlite`；数值只引 `jiangxi.sqlite` 的 sjms 表（且只代表 2004/2006 序列）；
清单特征/RPT 引 `jiangxi_bq.db`；2017 基价明文层不存在，金额对账只走 A 轨导出。

## 0. 数据侧接手后的三处纠错（2026-11-07，含作废表）

| 对象 | 处置 | 依据 |
|---|---|---|
| `gld.sqlite.std_conv`（12,957 行） | **规则内容有效、id 列作废**：同一条被滑窗重复命中（最大 359 次），去重 539 条规则；`rec_id/sid` 是记录自增序，不是子目 ID | `01` §24 + `tools\\63_verify_sid.py`（`sid=651` 规则「一般山地、丘陵地区敷设 人工*1.3」vs `norm_item` 651「5-242 设备基础钢模板」） |
| `gld.sqlite.conv_norm_link` | **全表 linked=N（作废）**：不能用 sid join 子目；「换算↔子目」必须先重解 `标准换算数据.dat` 四类定长记录 | 同上；`sid` 范围 2..15,332 连续、`rec_id==sid` 仅 1/7,366 |
| `gld.sqlite.conv_coverage` | **改名 `conv_coverage_invalid`，不得引用**（原报 6,283/86,185=7.29% 是编号巧合） | 同上 |

> 结论：**「选中定额 → 列出可用换算」当前不可实现**，标「待核实」；任何换算覆盖率数字不得对外引用。
> 有效资产：`std_conv_struct` 的规则内容（name/conv_name/coef/byte_off，7,366 条）、`material_swap_pool`、`material_alias`。
'''
# 保留原 §1 起正文
idx = t.find('\n## 1. 三库现状')
body = t[idx:] if idx > 0 else '\n' + t.split('\n', 6)[-1]
io.open(P, 'w', encoding='utf-8').write(new + body)
print('已写回；新长度', len(new + body), '；正文起点', idx)
