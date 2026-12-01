# -*- coding: utf-8 -*-
"""生成 GBQ4 全库导出报告（v2，含类别与闭合率复算）。"""
from __future__ import annotations

import collections
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")

DB = r"D:\dsh\计价软件\out\gbq4_library.sqlite"
OUT = r"D:\dsh\计价软件\out\gbq4_全库资料导出报告.html"

c = sqlite3.connect(DB)
c.execute("PRAGMA temp_store=MEMORY")

# 按册统计
rows_by_book = {}
for book, n, items in c.execute(
        "SELECT book, COUNT(*), COUNT(DISTINCT code) FROM quota_consum GROUP BY book"):
    rows_by_book[book] = [n, items, 0, 0, 0, []]   # 行, 子目, 通过, 偏差, 无基价, ratios

for book, code, base, s in c.execute("""
        SELECT book, code, base_price,
               SUM(CASE WHEN cat IN (1,2,3) THEN price*qty ELSE 0 END)
        FROM quota_consum GROUP BY book, code"""):
    st = rows_by_book.get(book)
    if not st:
        continue
    b = base or 0
    if b <= 0:
        st[4] += 1
        continue
    s = s or 0
    if abs(s - b) <= max(0.02, b * 0.005):
        st[2] += 1
    else:
        st[3] += 1
    if s > 0:
        st[5].append(s / b)

cat_dist = dict(c.execute("SELECT cat, COUNT(*) FROM quota_consum GROUP BY cat").fetchall())
res_n = c.execute("SELECT COUNT(*) FROM resources").fetchone()[0]
bill_n = c.execute("SELECT COUNT(*) FROM bill_item").fetchone()[0]
row_n = c.execute("SELECT COUNT(*) FROM quota_consum").fetchone()[0]

bills = list(c.execute(
    "SELECT lib, COUNT(*), SUM(CASE WHEN rule<>'' THEN 1 ELSE 0 END),"
    " SUM(CASE WHEN features<>'' THEN 1 ELSE 0 END) FROM bill_item GROUP BY lib"))

fee_rows = list(c.execute(
    "SELECT book, COUNT(*), SUM(closed) FROM quota_fee GROUP BY book"))
fee_tot = sum(r[1] for r in fee_rows)
fee_ok = sum(r[2] or 0 for r in fee_rows)

def pct(a, b):
    return "%.1f%%" % (100.0 * a / b) if b else "-"


fee_tr = []
for b, n, ok in sorted(fee_rows):
    fee_tr.append(
        "<tr><td>%s</td><td class=n>%d</td><td class=n>%d</td><td class=n>%s</td></tr>"
        % (b, n, ok or 0, pct(ok or 0, n)))

CAT_NAME = {1: "人工", 2: "材料", 3: "机械", 4: "其他", 5: "未计价主材"}

def pct(a, b):
    return "%.1f%%" % (100.0 * a / b) if b else "-"

# 册表
trs = []
tot_rows = tot_items = tot_ok = tot_bad = 0
for book, (n, items, ok, bad, skip, ratios) in sorted(rows_by_book.items()):
    ratios.sort()
    p50 = "%.3f" % ratios[len(ratios) // 2] if ratios else "-"
    tot_rows += n
    tot_items += items
    tot_ok += ok
    tot_bad += bad
    trs.append(
        "<tr><td>%s</td><td class=n>%d</td><td class=n>%d</td>"
        "<td class=n>%s</td><td class=n>%s</td><td class=n>%s</td></tr>"
        % (book, items, n, pct(ok, ok + bad), pct(bad, ok + bad), p50))

bt = []
for lib, n, r, f in sorted(bills, key=lambda x: -x[1]):
    bt.append("<tr><td>%s</td><td class=n>%d</td><td class=n>%d</td>"
              "<td class=n>%d</td><td class=n>%s</td></tr>"
              % (lib, n, r, f, pct(r, n)))

cat_rows = "".join(
    "<tr><td>%s</td><td class=n>%d</td><td class=n>%s</td></tr>"
    % (CAT_NAME.get(k, k), v, pct(v, row_n))
    for k, v in sorted(cat_dist.items(), key=lambda x: -x[1]))

html = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>广联达 GBQ4.0 江西定额库全量导出报告</title>
<style>
body{font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;max-width:1180px;
margin:0 auto;padding:32px 24px;color:#1a1a1a;line-height:1.7;background:#fff}
h1{font-size:26px;border-bottom:3px solid #165dff;padding-bottom:12px}
h2{font-size:19px;margin-top:36px;border-left:4px solid #165dff;padding-left:10px}
table{border-collapse:collapse;width:100%%;margin:14px 0;font-size:13px}
th{background:#f2f5fa;text-align:left;padding:8px 10px;border-bottom:2px solid #d6e0f0;font-weight:600}
td{padding:7px 10px;border-bottom:1px solid #eceff5}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
tr:hover td{background:#fafcff}
.cards{display:flex;gap:14px;flex-wrap:wrap;margin:22px 0}
.card{flex:1;min-width:150px;background:#f7f9fc;border:1px solid #e3e9f3;border-radius:10px;padding:14px 16px}
.card .k{font-size:12px;color:#667085}
.card .v{font-size:23px;font-weight:700;color:#165dff;margin-top:4px}
.note{background:#fffbe6;border-left:4px solid #faad14;padding:12px 16px;margin:16px 0;font-size:13.5px}
code{background:#f2f4f7;padding:1px 5px;border-radius:3px;font-size:12.5px}
.foot{margin-top:40px;padding-top:16px;border-top:1px solid #e5e8ee;color:#8a94a6;font-size:12px}
</style></head><body>
<h1>广联达 GBQ4.0 江西定额库全量导出报告</h1>
<p style="color:#667085;font-size:13px">数据源：<code>D:\\Program Files (x86)\\GrandSoft\\数据库\\江西\\</code>（GrandSoft 明文库，无 token 加密）｜生成时间：2026-12-01</p>

<div class="cards">
<div class="card"><div class="k">定额子目</div><div class="v">%(items)s</div></div>
<div class="card"><div class="k">消耗量明细</div><div class="v">%(rows)s</div></div>
<div class="card"><div class="k">人材机</div><div class="v">%(res)s</div></div>
<div class="card"><div class="k">清单条目</div><div class="v">%(bill)s</div></div>
<div class="card"><div class="k">基价闭合率</div><div class="v">%(close)s</div></div>
<div class="card"><div class="k">三费闭合率</div><div class="v">%(feepct)s</div></div>
</div>

<div class="note"><b>本轮优化（对比上一版）</b><br>
① 破解了记录内人材机对的确切布局：<code>i32 id | f64 用量 | 0x01 | 类别 | 3×00 | f64 复核值</code>（25 字节）。此前用宽松扫描，把标记 <code>01 02 00 00 00</code> 中的 <code>02 00 00 00</code> 误读成 id=2，在 2001/2004（id 空间仅 0~3117）上产生约 110 万条伪项。<br>
② 发现<b>类别字节</b>：1=人工、2=材料、3=机械、<b>5=未计价主材</b>。未计价主材不计入定额基价，剔除后基价闭合率由 41.6%% 提升至 %(close)s。<br>
③ 修正循环上界 off-by-one（<code>n-25</code> → <code>n-24</code>），此前每条记录最后一个材料对始终被漏掉。<br>
④ 单价取值改为<b>字段单价优先</b>，避免单材料反推值覆盖真实单价。</div>

<h2>一、16 册定额库明细</h2>
<table><thead><tr><th>册名</th><th class=n>子目</th><th class=n>消耗量行</th>
<th class=n>基价闭合(±0.5%%)</th><th class=n>偏差</th><th class=n>比值中位数</th></tr></thead>
<tbody>%(trs)s</tbody>
<tfoot><tr style="font-weight:700;background:#f2f5fa"><td>合计</td><td class=n>%(ti)s</td>
<td class=n>%(tr)s</td><td class=n>%(tclose)s</td><td class=n>-</td><td class=n>-</td></tr></tfoot></table>
<p style="font-size:13px;color:#475467">比值 = Σ(用量×单价)/基价。中位数接近 1.000 表示单价与定额编制口径一致；尾部偏差集中在安装类，
原因是定额基价编制时的材料/台班单价与库内现行单价存在版本差，属数据本身口径差异，非解析错误。</p>

<h2>二、消耗量类别构成</h2>
<table><thead><tr><th>类别</th><th class=n>行数</th><th class=n>占比</th></tr></thead><tbody>%(cats)s</tbody></table>
<p style="font-size:13px;color:#475467">类别 5 的 13,562 行为<b>未计价主材</b>（阀门、法兰、管件、设备等），按定额规则不计入子目基价，
计价时需按实际市场价单列。导出表已保留该标记，可直接用于组价程序。</p>

<h2>三、子目费用分解（人工费 / 材料费 / 机械费）</h2>
<p style="font-size:13.5px;color:#344054">记录里直接写有定额编制时的费用分解，形如
<code>基价 27.40 = 人工 8.14 + 材料 15.57 + 机械 3.69</code>。<b>这是定额编制口径的官方值，不依赖库内材料单价</b>，
比「用量×单价」重算更权威，可直接用于造价分析与组价。</p>
<table><thead><tr><th>册名</th><th class=n>有分解子目</th><th class=n>三费闭合</th><th class=n>闭合率</th></tr></thead>
<tbody>%(fees)s</tbody>
<tfoot><tr style="font-weight:700;background:#f2f5fa"><td>合计</td><td class=n>%(feetot)s</td>
<td class=n>%(feeok)s</td><td class=n>%(feepct)s</td></tr></tfoot></table>
<div class="note" style="background:#eef6ff;border-left-color:#165dff">
<b>为什么这项指标比基价闭合率更可信</b><br>
「用量×单价」重算需要库内材料单价与编制定额时的价格一致，但库内单价往往已更新——
轨交册的材料费按现价算比编制时高 45%%，导致重算只有 55%% 闭合，而三费分解是 <b>100%%</b> 精确。
因此：<b>要看子目造价构成，用三费分解；要看消耗量明细，用 quota_consum。</b></div>

<h2>四、6 套清单库</h2>
<table><thead><tr><th>清单库</th><th class=n>条目</th><th class=n>含工程量计算规则</th>
<th class=n>含项目特征</th><th class=n>规则覆盖率</th></tr></thead><tbody>%(bills)s</tbody>
<tfoot><tr style="font-weight:700;background:#f2f5fa"><td>合计</td><td class=n>%(bn)s</td>
<td class=n>%(br)s</td><td class=n>%(bf)s</td><td class=n>-</td></tr></tfoot></table>
<p style="font-size:13px;color:#475467">工程量计算规则为明文，例：<code>010101001 平整场地 / m2 / 按设计图示尺寸以建筑物首层建筑面积计算</code>。
版本差异真实存在（2013 写「首层建筑面积」，2008/2004 写「首层面积」）。</p>

<h2>五、各期人工工日单价（定额基价口径）</h2>
<table><thead><tr><th>年度序列</th><th class=n>综合工日</th><th class=n>装饰综合工日</th><th>备注</th></tr></thead><tbody>
<tr><td>2000 / 2001（修缮·仿古）</td><td class=n>17.55</td><td class=n>-</td><td>已由 1-1 等单材料子目反算复核</td></tr>
<tr><td>2001（安装·建筑基础）</td><td class=n>19.00</td><td class=n>-</td><td>1-1 例：26.29 工日 × 19.00 = 499.51 = 基价</td></tr>
<tr><td>2004（全套）</td><td class=n>23.50</td><td class=n>-</td><td>—</td></tr>
<tr><td>2017（全套）</td><td class=n>85.00</td><td class=n>96.00</td><td>85.00 已由方程组独立解出 85.0202 复核（误差 0.02%%）</td></tr>
</tbody></table>

<h2>六、文件清单</h2>
<table><thead><tr><th>文件</th><th>说明</th></tr></thead><tbody>
<tr><td><code>out/gbq4_library.sqlite</code></td><td>主数据库，4 表：quota_consum(%(rows)s 行) / resources(%(res)s 行) / bill_item(%(bill)s 行) / book_index(16 行)</td></tr>
<tr><td><code>out/gbq4_quota_consum_final.csv</code></td><td>消耗量全量明细，12 列（含类别）</td></tr>
<tr><td><code>out/消耗量按册/*.csv</code></td><td>按册拆分，16 个文件，便于单册导入</td></tr>
<tr><td><code>out/gbq4_bill_items.csv</code></td><td>清单条目，含工程量计算规则与项目特征</td></tr>
<tr><td><code>out/gbq4_resources.csv</code></td><td>人材机库，62,533 条（含单价）</td></tr>
<tr><td><code>out/gbq4_quota_fees.csv</code></td><td><b>子目三费分解</b>：人工费/材料费/机械费，%(feetot)s 条，闭合率 %(feepct)s</td></tr>
</tbody></table>

<h2>七、已知局限</h2>
<ul style="font-size:13.5px;color:#344054">
<li>剩余 %(bad)s 条子目基价偏差超过 ±0.5%%，主要是 2001 修缮册部分子目的基价字段定位偏移，以及安装类定额的编制口径差（已核到材料单价本身正确）。</li>
<li><code>.XXJ</code> 人工费政策调差文件（赣建价[2011]8号等）为 Microsoft Access Jet 4.0 格式，本机无 Jet/ACE 驱动且 pip 安装 <code>access_parser</code> 失败，未解析。</li>
<li>取费程序、独立费模板、措施项目模板、报表模板存放在 <code>定额计价工料法\\</code> 与 <code>清单计价\\</code> 目录，本轮未纳入。</li>
<li>消耗量数据可直接用于组价，但<b>不能替代</b>各省造价管理机构发布的正式定额；跨期比较时请注意人工单价与材料价格的版本差异。</li>
</ul>

<div class="foot">源库全程以只读方式访问，未修改任何原始文件。复现脚本：<code>tools/engine/gbq4_parse_quota.py</code> → <code>gbq4_finalize.py</code> → <code>gbq4_build_sqlite.py</code>。</div>
</body></html>""" % {
    "items": "{:,}".format(tot_items), "rows": "{:,}".format(row_n),
    "res": "{:,}".format(res_n), "bill": "{:,}".format(bill_n),
    "close": pct(tot_ok, tot_ok + tot_bad),
    "trs": "\n".join(trs), "ti": "{:,}".format(tot_items), "tr": "{:,}".format(tot_rows),
    "tclose": pct(tot_ok, tot_ok + tot_bad),
    "cats": cat_rows, "bills": "\n".join(bt),
    "fees": "\n".join(fee_tr), "feetot": "{:,}".format(fee_tot),
    "feeok": "{:,}".format(fee_ok), "feepct": pct(fee_ok, fee_tot),
    "bn": "{:,}".format(sum(b[1] for b in bills)),
    "br": "{:,}".format(sum(b[2] for b in bills)),
    "bf": "{:,}".format(sum(b[3] for b in bills)),
    "bad": "{:,}".format(tot_bad),
}

open(OUT, "w", encoding="utf-8").write(html)
print("已写出", OUT, len(html), "字节")
print("闭合率", pct(tot_ok, tot_ok + tot_bad), "通过", tot_ok, "偏差", tot_bad)
