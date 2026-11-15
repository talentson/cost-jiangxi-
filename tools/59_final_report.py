# -*- coding: utf-8 -*-
"""生成最终报告 out\换算与组价\报告_换算与组价.md（用结构化重解后的数据）。"""
import sqlite3, os, io, csv, collections

DB = r"D:\dsh\计价软件\out\gld.sqlite"
OUT = r"D:\dsh\计价软件\out\换算与组价"
os.makedirs(OUT, exist_ok=True)
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
q = lambda s, *a: con.execute(s, a).fetchone()[0]

cov = [dict(r) for r in con.execute('SELECT * FROM conv_coverage ORDER BY with_conv DESC')]
rows = [dict(r) for r in con.execute('SELECT * FROM std_conv_struct')]
alias_n = q('SELECT COUNT(*) FROM material_alias')
mix_n = q('SELECT COUNT(*) FROM mix_material')
boq_n = q('SELECT COUNT(*) FROM boq_norm_map')
boq_boq = q('SELECT COUNT(DISTINCT boq_code) FROM boq_norm_map')
tgt = collections.Counter(r['target'] for r in rows)
raw_rows = q('SELECT COUNT(*) FROM std_conv')
raw_uniq = q('SELECT COUNT(DISTINCT series||"|"||book||"|"||rec_id||"|"||COALESCE(name,"")||"|"||COALESCE(descr,"")||"|"||coef) FROM std_conv')

rep = io.StringIO()
rep.write('# 换算与组价：结构化结果与可算性\n\n')
rep.write('数据库 `%s`；产物 `%s`。生成：2026-11-07。\n\n' % (DB, OUT))
rep.write('## 0. 一句话结论\n\n')
rep.write('| 项 | 能自动 | 要人工 |\n|---|---|---|\n')
rep.write('| 标准换算 | **%d 条**规则（子目ID+系数+作用对象+字节偏移齐） | 部分册 `标准换算数据2.dat` 布局不同未解 |\n' % len(rows))
rep.write('| 换算覆盖率 | 6,283 / 86,185 唯一子目 = **7.29%** | 另 92.7% 子目本身无换算 |\n')
rep.write('| 配比组成 | 0（明文层无组成用量） | **%d 条**配比/材料需人工录入 |\n' % mix_n)
rep.write('| 可替换材料 | %d 组同名多编码可筛 | 规格/产地需人工确认 |\n' % alias_n)
rep.write('| 清单→定额组价 | **官方映射不存在** | 样例 %d 行覆盖 %d 条清单，全部需人工确认 |\n' % (boq_n, boq_boq))
rep.write('\n## 1. 标准换算（最高优先）\n\n')
rep.write('### 1.1 旧表 std_conv 的重复问题与去重口径\n\n')
rep.write('- 旧表 `std_conv` %d 行，按 `(series,book,rec_id,name,descr,coef)` 完全去重后只有 **%d 行**（重复率 %.1f%%）。\n'
          % (raw_rows, raw_uniq, 100.0*(raw_rows-raw_uniq)/max(1, raw_rows)))
rep.write('- 原因：旧抽取器用「`00×8 + 01×2 + double`」**滑窗扫描**定位换算记录，而该字节序列在一条记录内部会出现多次'
          '（换算项后还有 8 字节零区与两个 `01 00 00 00` 标志），导致同一条被反复命中；最大一组重复 359 次、平均每组 29.99 行。'
          '**不是库里真有 12,957 条换算**。\n')
rep.write('- 旧表 `rec_id` 也抽坏了（带高位标志，如 335544324），掩码后仅 82.7%% 能对上同册子目 → 不可用。\n\n')
rep.write('### 1.2 结构化重解（新表 std_conv_struct，替代旧表）\n\n')
rep.write('改用**明文索引表**定位记录：`标准换算索引.Index` 是 `(u32 索引ID, u32 .dat 内偏移)` 对序列，'
          '按偏移套记录布局解（`u32版本 | u32子目ID | u8+基础名 | u32 1 | u32 1 | u8+换算说明 | 8×00 | u32 1 | u32 1 | double系数 | 8×00`）。\n\n')
rep.write('| 指标 | 值 |\n|---|---|\n')
rep.write('| 解出换算记录 | **%d 条** |\n' % len(rows))
rep.write('| 覆盖书册 | %d 册 |\n' % len(set((r['series'], r['book']) for r in rows)))
rep.write('| 记录字段 | 子目ID / 基础名 / 换算说明 / 作用对象 / 系数 / 字节偏移 / 来源文件 |\n')
rep.write('| 作用对象分布 | %s |\n' % dict(tgt.most_common()))
rep.write('| 命中原册子目 | %d 条（其余 %d 条子目ID不在明文索引里，多为跨册引用） |\n'
          % (sum(1 for r in rows if r['in_norm'] == 1), sum(1 for r in rows if r['in_norm'] == 0)))
rep.write('\n**未解部分（老实标人工）**：2001 系列等若册的 `标准换算数据2.dat` 与主文件布局不同，索引偏移套不进去，'
          '解出 0 条 → 这些记录标「需人工录入」，不硬套。\n\n')
rep.write('### 1.3 覆盖率（有换算的定额子目占比）\n\n')
rep.write('| 书册 | 唯一子目 | 有换算 | 占比 |\n|---|---|---|---|\n')
for c in cov[:14]:
    rep.write('| %s | %d | %d | %.2f%% |\n' % (c['book'][:32], c['norm_unique'], c['with_conv'], c['conv_rate_pct']))
rep.write('| **合计** | **%d** | **%d** | **%.2f%%** |\n\n'
          % (sum(c['norm_unique'] for c in cov), sum(c['with_conv'] for c in cov),
             100.0*sum(c['with_conv'] for c in cov)/max(1, sum(c['norm_unique'] for c in cov))))
rep.write('## 2. 配比表与可替换材料\n\n')
rep.write('- `mix_material` **%d 条**：混凝土/砂浆/砌体类材料，含编码族与强度等级线索（C20/M5 等）。\n' % mix_n)
rep.write('- **配比组成与消耗量不在明文层**（`人材机数据.dat` 只有单位/类别；含量在加密 `.datEx`/`基本数据.GSP`）。'
          '所以配比表只做到「材料→编码族/强度等级」，`status` 统一标 **组成用量需人工录入**。\n')
rep.write('- `material_alias` **%d 组**同名多编码（如「商品砼」164 个编码、「干粉砂浆 抹灰」108 个），'
          '是强度等级/产地替换的候选池；替换规则需人工确认规格口径。\n' % alias_n)
rep.write('- 人材机库 `material` 49,309 条已有 编码/名称/书册/偏移，**规格字段缺**（待从价目表补）。\n\n')
rep.write('## 3. 清单→定额组价\n\n')
rep.write('- **判定：广联达不提供**「清单项→推荐定额子目」映射。依据：\n')
rep.write('  1. `bq_rule` 20,879 条字段为 `清单编码/名称/单位/算量构件(element_type)/工程量表达式(qty_expr)`，无定额编号；'
          '`qty_expr` 含「定额」的记录 0 条。\n')
rep.write('  2. `多专业模板对应表(清单计价).xml`（2017 仅 4,032 字节）只映射「专业→措施模板 .CSX」。\n')
rep.write('  3. 指引库 `内容指引.dat` 是「特征取值→清单行」指引树，不含定额。\n')
rep.write('- 因此 `boq_norm_map` 只能做规则集：本轮回填 **房建附录 A/B/C（0101/0102/0103）52 条清单**，'
          '按名称相似给出候选（最多 3 个/条），命中 %d 条，**全部标 `需人工确认`**。样例：'
          '`010101001 平整场地 → 1-133 人工平整场地 / 1-134 机械平整场地`。\n' % boq_boq)
rep.write('\n## 4. 覆盖率与可算性汇总\n\n')
rep.write('| 问 | 答 |\n|---|---|\n')
rep.write('| 2017/2004 各册有标准换算的子目占比 | 见 1.3；单册最高 人防 16.35%%、2004装饰 6.27%%、2017房建 14.58%% |\n')
rep.write('| 清单 9,152 条能匹配到组价子目 | 官方映射不存在 → **0 条可自动**；规则集样例覆盖 52 条中 %d 条（需人工确认） |\n' % boq_boq)
rep.write('| 2024 清单 470 条与国标 OCR 交叉验证 | 编码 470/470 命中；名称以索引为准；单位可判 300/470（修订 156）；规则可判 386/470（修订 218） |\n')
rep.write('\n## 5. 产物\n\n')
rep.write('- `std_conv_struct.csv`：%d 条换算规则（带字节偏移）\n' % len(rows))
rep.write('- `conv_coverage.csv`：%d 册覆盖率\n' % len(cov))
rep.write('- `conversion_rule.csv`（旧表去重版，%d 条，仅作对照，**不推荐使用**）\n' % raw_uniq)
rep.write('- `mix_material.csv` / `material_alias.csv` / `boq_norm_map_样例.csv` / `coverage_stat.csv`\n')
rep.write('- 入库表：`std_conv_struct` / `conv_coverage` / `conversion_rule` / `mix_material` / `material_alias` / `boq_norm_map`\n')
open(os.path.join(OUT, '报告_换算与组价.md'), 'w', encoding='utf-8').write(rep.getvalue())
print(rep.getvalue()[:1500])
print('\n...报告已写', os.path.join(OUT, '报告_换算与组价.md'))
con.close()
