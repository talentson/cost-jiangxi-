# -*- coding: utf-8 -*-
"""生成三栏界面原型（单文件 HTML，数据取自 project.db + 参考库）。

用法：python tools/ux/make_prototype.py <项目目录> [输出路径]
"""
import html
import json
import os
import sqlite3
import sys

sys.path.insert(0, r"D:/dsh/计价软件")
sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")
from tools.engine.boq_check import check_db  # noqa: E402
from tools.engine.plan_price import plans_for  # noqa: E402

TEMPLATE = """<!doctype html>
<html lang="zh"><head><meta charset="utf-8"><title>计价工作台 · 原型</title>
<style>
*{box-sizing:border-box}body{margin:0;font:14px/1.5 "Segoe UI","Microsoft YaHei",sans-serif;color:#1f2733;background:#eef1f5}
header{display:flex;align-items:center;gap:16px;padding:10px 16px;background:#1f2b3a;color:#e8eef6}
header .title{font-weight:600}header .meta{font-size:12px;opacity:.75}
header .right{margin-left:auto;display:flex;gap:8px;align-items:center}
input[type=search]{width:260px;padding:6px 10px;border-radius:6px;border:1px solid #3a4a5e;background:#26344a;color:#dbe6f3}
.wrap{display:grid;grid-template-columns:260px 1fr 340px;gap:10px;padding:10px;height:calc(100vh - 52px)}
.panel{background:#fff;border-radius:10px;box-shadow:0 1px 3px rgba(20,40,70,.12);overflow:auto}
.panel h3{margin:0;padding:10px 12px;font-size:13px;color:#5b6b80;border-bottom:1px solid #eef1f5;position:sticky;top:0;background:#fff}
.tree div{padding:7px 12px;border-bottom:1px solid #f4f6f9;cursor:pointer}
.tree div.active{background:#eef4ff;color:#1f4fd8;font-weight:600}
.badge{font-size:11px;padding:1px 6px;border-radius:9px;margin-left:6px}
.b-warn{background:#fff3e0;color:#a35b00}.b-bad{background:#fdeaea;color:#b3261e}.b-ok{background:#e8f5e9;color:#1b5e20}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{padding:7px 10px;border-bottom:1px solid #f1f4f8;text-align:left;white-space:nowrap}
th{background:#f7f9fc;color:#5b6b80;font-weight:600;position:sticky;top:0}
tbody tr:hover{background:#f6f9ff}td.num{text-align:right;font-variant-numeric:tabular-nums}
tr.sel{background:#eef4ff}
.card{border:1px solid #eef1f5;border-radius:8px;margin:8px;padding:10px}
.card .h{font-weight:600;margin-bottom:6px}
.card .row{display:flex;justify-content:space-between;font-size:12px;color:#5b6b80}
.k{color:#8a97a8}.warn{color:#a35b00}
footer{position:fixed;bottom:0;left:0;right:0;padding:6px 16px;background:#f7f9fc;border-top:1px solid #e6ebf2;font-size:12px;color:#5b6b80;display:flex;gap:18px}
</style></head><body>
<header>
  <span class="title">计价工作台</span>
  <span class="meta">__PROJ__ ｜ 体系 __SYSTEM__ ｜ 计税 __TAX__</span>
  <span class="right"><span class="meta">Ctrl+K 命令面板</span>
  <input type="search" placeholder="搜索清单编码 / 名称 / 特征"></span>
</header>
<div class="wrap">
  <div class="panel tree">
    <h3>工程树</h3>
    <div class="active">整个项目 <span class="badge b-warn">__UNPRICED__ 未组价</span></div>
    <div>分部分项 <span class="badge b-warn">__FINDINGS__ 体检</span></div>
    <div>措施项目</div><div>其他项目</div><div>规费税金</div>
    <div style="margin-top:8px;color:#8a97a8;font-size:12px;padding:6px 12px">参考库：856 对 / 514 清单</div>
  </div>
  <div class="panel">
    <h3>清单（__N__ 条）— 点行查看组价方案</h3>
    <table><thead><tr><th>编码</th><th>名称</th><th>单位</th><th>工程量</th><th>综合单价</th><th>合价</th><th>状态</th></tr></thead>
    <tbody>__ROWS__</tbody></table>
  </div>
  <div class="panel">
    <h3>上下文：组价方案</h3>
    __CARDS__
    <h3 style="border-top:1px solid #eef1f5">体检问题（__FINDINGS__）</h3>
    __ISSUES__
  </div>
</div>
<footer><span>Σ 组成行 = 总造价 ✓（恒等式 0.00）</span><span>未组价 __UNPRICED__ 条</span>
<span>体检 __FINDINGS__ 项</span><span>导出：xlsx / ods / pdf（当前选择集）</span></footer>
</body></html>"""


def build(project_dir: str, out_path: str) -> str:
    db = os.path.join(project_dir, "project.db")
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    bills = con.execute("SELECT code,name,unit,qty,ref_amount FROM boq_item ORDER BY id").fetchall() \
        if "ref_amount" in {r[1] for r in con.execute("PRAGMA table_info(boq_item)")} \
        else con.execute("SELECT code,name,unit,qty,0 AS ref_amount FROM boq_item ORDER BY id").fetchall()
    rep = check_db(con)
    proj = con.execute("SELECT name FROM project LIMIT 1").fetchone()
    fee = con.execute("SELECT regime,total FROM fee_result ORDER BY id DESC LIMIT 1").fetchone()
    con.close()
    proj_name = proj[0] if proj else os.path.basename(project_dir)

    rows, cards = [], []
    for i, b in enumerate(bills[:80]):
        plans = plans_for(b["code"])
        status = f'<span class="badge b-ok">{len(plans)} 方案</span>' if plans else '<span class="badge b-warn">未组价</span>'
        rows.append(
            f'<tr class="{"sel" if i == 0 else ""}"><td>{html.escape(b["code"])}</td>'
            f'<td>{html.escape(b["name"] or "")}</td><td>{html.escape(b["unit"] or "")}</td>'
            f'<td class="num">{b["qty"] if b["qty"] is not None else "—"}</td><td class="num">—</td><td class="num">{b["ref_amount"] or "—"}</td>'
            f'<td>{status}</td></tr>')
        if i < 3:
            if plans:
                body = "".join(
                    f'<div class="row"><span>{html.escape(r.quota)} {html.escape(r.name[:16])}</span>'
                    f'<span>含量 {r.content} · 基价 {r.base}</span></div>' for r in plans[0].rows)
                cards.append(f'<div class="card"><div class="h">{html.escape(b["name"] or b["code"])}'
                             f'<span class="badge b-ok">{len(plans)} 套法</span></div>'
                             f'<div class="row k"><span>来源：{html.escape(plans[0].source[:20])}</span>'
                             f'<span>直接费 {plans[0].cost}</span></div>{body}</div>')
            else:
                cards.append(f'<div class="card"><div class="h">{html.escape(b["name"] or b["code"])}</div>'
                             f'<div class="row warn"><span>无历史套法</span><span>可参考相似清单</span></div></div>')

    issues = "".join(
        f'<div class="card"><div class="h">{html.escape(f.rule)}</div>'
        f'<div class="row"><span>{html.escape(f.code or "-")}</span><span>{html.escape(f.message[:26])}</span></div></div>'
        for f in rep.findings[:6])

    doc = TEMPLATE
    repl = {
        "__PROJ__": html.escape(proj_name), "__SYSTEM__": "jx-2013-2017", "__TAX__": "一般计税",
        "__UNPRICED__": str(sum(1 for b in bills if not plans_for(b["code"]))),
        "__FINDINGS__": str(len(rep.findings)), "__N__": str(len(bills)),
        "__ROWS__": "".join(rows), "__CARDS__": "".join(cards),
        "__ISSUES__": issues or "<div class='card'>无</div>",
    }
    for k, v in repl.items():
        doc = doc.replace(k, v)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    open(out_path, "w", encoding="utf-8").write(doc)
    return out_path


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else r"D:/dsh/计价软件/out/proj2017_demo"
    dst = sys.argv[2] if len(sys.argv) > 2 else r"D:/dsh/计价软件/out/ux/prototype.html"
    print("写出", build(src, dst))
