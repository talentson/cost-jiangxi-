# -*- coding: utf-8 -*-
"""生成可交互三栏工作台原型（单文件 HTML，数据内嵌 JSON）。

交互：搜索过滤、点行切换右侧方案、体检问题定位、Ctrl+K 命令面板。
用法：python tools/ux/make_prototype.py <项目目录> [输出路径]
"""
import json
import os
import sqlite3
import sys

sys.path.insert(0, r"D:/dsh/计价软件")
sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")
from tools.engine.boq_check import check_db  # noqa: E402
from tools.engine.plan_price import plans_for  # noqa: E402

HTML = r"""<!doctype html><html lang="zh"><head><meta charset="utf-8">
<title>计价工作台 · 原型</title>
<style>
*{box-sizing:border-box}body{margin:0;font:14px/1.5 "Segoe UI","Microsoft YaHei",sans-serif;color:#1f2733;background:#eef1f5}
header{display:flex;align-items:center;gap:14px;padding:10px 16px;background:#1f2b3a;color:#e8eef6}
header .title{font-weight:600}header .meta{font-size:12px;opacity:.75}
header .right{margin-left:auto;display:flex;gap:8px;align-items:center}
input[type=search]{width:280px;padding:6px 10px;border-radius:6px;border:1px solid #3a4a5e;background:#26344a;color:#dbe6f3}
.wrap{display:grid;grid-template-columns:240px 1fr 360px;gap:10px;padding:10px;height:calc(100vh - 84px)}
.panel{background:#fff;border-radius:10px;box-shadow:0 1px 3px rgba(20,40,70,.12);overflow:auto}
.panel h3{margin:0;padding:10px 12px;font-size:13px;color:#5b6b80;border-bottom:1px solid #eef1f5;position:sticky;top:0;background:#fff;z-index:1}
.tree div{padding:7px 12px;border-bottom:1px solid #f4f6f9;cursor:pointer}
.tree div.active{background:#eef4ff;color:#1f4fd8;font-weight:600}
.badge{font-size:11px;padding:1px 6px;border-radius:9px;margin-left:6px}
.b-warn{background:#fff3e0;color:#a35b00}.b-ok{background:#e8f5e9;color:#1b5e20}.b-bad{background:#fdeaea;color:#b3261e}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{padding:7px 10px;border-bottom:1px solid #f1f4f8;text-align:left;white-space:nowrap}
th{background:#f7f9fc;color:#5b6b80;font-weight:600;position:sticky;top:0;z-index:1}
tbody tr{cursor:pointer}tbody tr:hover{background:#f6f9ff}td.num{text-align:right;font-variant-numeric:tabular-nums}
tr.sel{background:#eef4ff}
.card{border:1px solid #eef1f5;border-radius:8px;margin:8px;padding:10px}
.card .h{font-weight:600;margin-bottom:6px;display:flex;justify-content:space-between}
.row{display:flex;justify-content:space-between;font-size:12px;color:#5b6b80;gap:10px}
.warn{color:#a35b00}.muted{color:#8a97a8}
footer{position:fixed;bottom:0;left:0;right:0;padding:6px 16px;background:#f7f9fc;border-top:1px solid #e6ebf2;font-size:12px;color:#5b6b80;display:flex;gap:18px}
#palette{position:fixed;inset:80px auto auto 50%;transform:translateX(-50%);width:520px;background:#fff;border-radius:10px;box-shadow:0 12px 40px rgba(15,30,60,.25);display:none;z-index:9}
#palette input{width:100%;padding:12px 14px;border:0;border-bottom:1px solid #eef1f5;font-size:14px;outline:none}
#palette .item{padding:9px 14px;cursor:pointer;font-size:13px}#palette .item:hover{background:#f2f6ff}
</style></head><body>
<header><span class="title">计价工作台</span>
<span class="meta" id="hdr"></span>
<span class="badge b-ok" title="当前导出方案">投标方报表 · 19 表（含表-09）</span>
<span class="right"><span class="meta">Ctrl+K 命令面板 · Ctrl+Shift+E 导出</span>
<input id="q" type="search" placeholder="搜索清单编码 / 名称 / 特征">
<button id="exp" style="padding:6px 12px;border-radius:6px;border:0;background:#3b82f6;color:#fff;cursor:pointer">一键导出</button></span></header>
<div class="wrap">
 <div class="panel tree"><h3>工程树</h3>
  <div class="active">整个项目 <span class="badge b-warn" id="b-unp"></span></div>
  <div>分部分项 <span class="badge b-warn" id="b-chk"></span></div>
  <div>措施项目</div><div>其他项目</div><div>规费税金</div>
  <div class="muted" style="padding:8px 12px;font-size:12px">参考库：856 对 / 514 清单</div></div>
 <div class="panel"><h3 id="tbl-h">清单</h3>
  <table><thead><tr><th>编码</th><th>名称</th><th>单位</th><th>工程量</th><th>合价</th><th>状态</th></tr></thead>
  <tbody id="rows"></tbody></table></div>
 <div class="panel"><h3>上下文：组价方案</h3><div id="plans"></div>
  <h3 style="border-top:1px solid #eef1f5">体检问题</h3><div id="issues"></div></div>
</div>
<footer><span>Σ 组成行 = 总造价 ✓</span><span id="f-unp"></span><span id="f-chk"></span><span>导出：xlsx / ods / pdf（当前选择集）</span></footer>
<div id="palette"><input placeholder="输入命令：体检 / 计价 / 导出 / 切换体系"><div id="pitems"></div></div>
<script>
const DATA = __DATA__;
const rowsEl = document.getElementById('rows');
const plansEl = document.getElementById('plans');
const issuesEl = document.getElementById('issues');
document.getElementById('hdr').textContent = DATA.proj + ' ｜ 体系 ' + DATA.system + ' ｜ 计税 ' + DATA.tax;
document.getElementById('b-unp').textContent = DATA.unpriced + ' 未组价';
document.getElementById('b-chk').textContent = DATA.issues.length + ' 体检';
document.getElementById('tbl-h').textContent = '清单（' + DATA.bills.length + ' 条）— 点行查看组价方案';
document.getElementById('f-unp').textContent = '未组价 ' + DATA.unpriced + ' 条';
document.getElementById('f-chk').textContent = '体检 ' + DATA.issues.length + ' 项';

function esc(s){return (s||'').replace(/[&<>]/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}
function renderPlans(bill){
  const ps = bill.plans || [];
  if(!ps.length){
    const ref = bill.similar ? '<div class="row"><span>相似清单</span><span>'+esc(bill.similar)+'</span></div>' : '';
    plansEl.innerHTML = '<div class="card"><div class="h"><span>'+esc(bill.name||bill.code)+'</span><span class="badge b-warn">无历史套法</span></div>'+ref+'</div>';
    return;
  }
  const lo = Math.min(...ps.map(p=>p.cost)), hi = Math.max(...ps.map(p=>p.cost));
  let html = '<div class="card"><div class="h"><span>'+esc(bill.name||bill.code)+'</span><span class="badge b-ok">'+ps.length+' 套法</span></div>'
    + '<div class="row muted"><span>直接费区间</span><span>'+lo.toFixed(2)+' ~ '+hi.toFixed(2)+'</span></div></div>';
  ps.forEach((p,i)=>{
    const body = p.rows.map(r=>'<div class="row"><span>'+esc(r.quota)+' '+esc(r.name)+'</span><span>含量 '+r.content+' · 基价 '+r.base+'</span></div>').join('');
    html += '<div class="card"><div class="h"><span>方案 '+(i+1)+'</span><span>'+p.cost.toFixed(2)+'</span></div>'
      + '<div class="row muted"><span>来源</span><span>'+esc(p.source)+'</span></div>'+body+'</div>';
  });
  plansEl.innerHTML = html;
}
function renderRows(list){
  rowsEl.innerHTML = list.map((b,i)=>'<tr data-i="'+i+'"><td>'+esc(b.code)+'</td><td>'+esc(b.name)+'</td><td>'+esc(b.unit)+'</td>'
    + '<td class="num">'+(b.qty==null?'—':b.qty)+'</td><td class="num">'+(b.amount||'—')+'</td>'
    + '<td>'+(b.plans&&b.plans.length? '<span class="badge b-ok">'+b.plans.length+' 方案</span>':'<span class="badge b-warn">未组价</span>')+'</td></tr>').join('');
  [...rowsEl.children].forEach(tr=>tr.onclick=()=>{
    [...rowsEl.children].forEach(x=>x.classList.remove('sel'));
    tr.classList.add('sel'); renderPlans(list[+tr.dataset.i]);
  });
  if(list.length) renderPlans(list[0]);
}
renderRows(DATA.bills);
issuesEl.innerHTML = DATA.issues.slice(0,10).map((f,i)=>'<div class="card issue" data-code="'+esc(f.code)+'"><div class="h"><span>'+esc(f.rule)+'</span><span class="muted">'+esc(f.code||'-')+'</span></div><div class="row">'+esc(f.message)+'</div></div>').join('') || '<div class="card">无</div>';
issuesEl.querySelectorAll('.issue').forEach(el=>el.onclick=()=>{
  const code = el.dataset.code; if(!code) return;
  const tr = [...rowsEl.children].find(x=>x.firstChild.textContent===code);
  if(tr){ tr.scrollIntoView({block:'center'}); [...rowsEl.children].forEach(x=>x.classList.remove('sel')); tr.classList.add('sel');
    const i=[...rowsEl.children].indexOf(tr); renderPlans(DATA.bills.filter(b=>true)[i]); }
});

document.getElementById('exp').onclick = ()=>{
  const head = ['清单编码','名称','单位','工程量','合价','方案数'];
  const lines = [head.join(',')].concat(DATA.bills.map(b=>[b.code,b.name,b.unit,b.qty??'',b.amount??'',(b.plans||[]).length].join(',')));
  const blob = new Blob(['\ufeff'+lines.join('\n')], {type:'text/csv;charset=utf-8'});
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob);
  a.download = '导出包.csv'; a.click(); URL.revokeObjectURL(a.href);
  document.getElementById('f-chk').textContent = '已导出 ' + DATA.bills.length + ' 行（与界面同源）';
};
document.getElementById('q').oninput = e=>{
  const k = e.target.value.trim();
  renderRows(!k?DATA.bills:DATA.bills.filter(b=>(b.code+b.name+(b.feature||'')).includes(k)));
};
const cmds = ['清单体检','计价（2017 口径）','一键导出 xlsx/ods/pdf','切换体系 2008/2013/2017','打开参考库','查看体检问题'];
const pal = document.getElementById('palette');
document.getElementById('pitems').innerHTML = cmds.map(c=>'<div class="item">'+c+'</div>').join('');
document.addEventListener('keydown', e=>{
  if(e.ctrlKey && e.key.toLowerCase()==='k'){e.preventDefault();pal.style.display='block';pal.querySelector('input').focus();}
  if(e.key==='Escape'){pal.style.display='none';}
});
</script></body></html>"""


def build(project_dir: str, out_path: str) -> str:
    db = os.path.join(project_dir, "project.db")
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    cols = {r[1] for r in con.execute("PRAGMA table_info(boq_item)")}
    amt = "ref_amount" if "ref_amount" in cols else "0"
    feat = "feature" if "feature" in cols else "''"
    bills = con.execute(
        f"SELECT code,name,unit,qty,{feat} AS feature,{amt} AS amount FROM boq_item ORDER BY id").fetchall()
    rep = check_db(con)
    proj = con.execute("SELECT name FROM project LIMIT 1").fetchone()
    con.close()

    out_bills, unpriced = [], 0
    for b in bills:
        plans = plans_for(b["code"])[:3]
        if not plans:
            unpriced += 1
        out_bills.append({
            "code": b["code"], "name": b["name"] or "", "unit": b["unit"] or "",
            "qty": None if b["qty"] is None else float(b["qty"]),
            "feature": b["feature"] or "", "amount": b["amount"],
            "plans": [{"source": p.source[:28], "cost": float(p.cost), "conf": p.confidence,
                       "rows": [{"quota": r.quota, "name": r.name[:18], "content": float(r.content),
                                 "base": float(r.base)} for r in p.rows[:4]]} for p in plans],
            "similar": "可参考历史同类清单" if not plans else "",
        })
    data = {"proj": proj[0] if proj else os.path.basename(project_dir),
            "system": "jx-2013-2017", "tax": "一般计税",
            "bills": out_bills, "unpriced": unpriced,
            "issues": [{"rule": f.rule, "code": f.code, "message": f.message} for f in rep.findings]}
    doc = HTML.replace("__DATA__", json.dumps(data, ensure_ascii=False))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    open(out_path, "w", encoding="utf-8").write(doc)
    return out_path


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else r"D:/dsh/计价软件/out/proj2017_demo"
    dst = sys.argv[2] if len(sys.argv) > 2 else r"D:/dsh/计价软件/out/ux/prototype.html"
    print("写出", build(src, dst))
