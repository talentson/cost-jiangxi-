# -*- coding: utf-8 -*-
"""计价软件 Web 入口（FastAPI）：本地浏览器打开，接口与 CLI 同源。

启动：uvicorn app.main:app --port 8099
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, File, Form, HTTPException, UploadFile  # noqa: E402
from fastapi.responses import HTMLResponse  # noqa: E402

from app import service  # noqa: E402

app = FastAPI(title="计价工作台", version="0.1")

PAGE = r"""<!doctype html><html lang="zh"><head><meta charset="utf-8">
<title>计价工作台</title>
<style>body{margin:0;font:14px/1.6 "Microsoft YaHei",sans-serif;background:#eef1f5;color:#1f2733}
header{background:#1f2b3a;color:#e8eef6;padding:10px 16px;display:flex;gap:12px;align-items:center}
main{display:grid;grid-template-columns:220px 1fr 340px;gap:10px;padding:10px;height:calc(100vh - 52px)}
.panel{background:#fff;border-radius:10px;box-shadow:0 1px 3px rgba(20,40,70,.12);overflow:auto}
h3{margin:0;padding:9px 12px;font-size:13px;color:#5b6b80;border-bottom:1px solid #eef1f5}
.item{padding:7px 12px;border-bottom:1px solid #f5f7fa;cursor:pointer}.item:hover{background:#f2f6ff}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{padding:6px 10px;border-bottom:1px solid #f1f4f8;text-align:left}
th{background:#f7f9fc;color:#5b6b80}tr:hover{background:#f6f9ff;cursor:pointer}
.card{border:1px solid #eef1f5;border-radius:8px;margin:8px;padding:10px}
.muted{color:#8a97a8;font-size:12px}</style></head><body>
<header><b>计价工作台</b><span id="hdr" class="muted"></span>
<input id="up" type="file" accept=".xlsx,.xls" style="margin-left:12px">
<button id="imp" style="padding:6px 12px;border:0;border-radius:6px;background:#7c3aed;color:#fff;cursor:pointer">导入清单</button>
<select id="ed" title="推荐版次" style="padding:5px 8px;border-radius:6px;border:1px solid #c9d4e2">
<option value="">全部版次</option><option value="2006">2006</option><option value="2017">2017</option><option value="2023">2023</option></select>
<button id="cand" style="padding:6px 12px;border:0;border-radius:6px;background:#7c3aed;color:#fff;cursor:pointer">候选核对</button>
<button id="q" style="padding:6px 12px;border:0;border-radius:6px;background:#475569;color:#fff;cursor:pointer">定额库质量</button>
<button id="sum" style="padding:6px 12px;border:0;border-radius:6px;background:#334155;color:#fff;cursor:pointer">体检汇总</button>
<button id="pipe" style="padding:6px 12px;border:0;border-radius:6px;background:#b45309;color:#fff;cursor:pointer">一键计价导出</button>
<button id="trace" style="margin-left:auto;padding:6px 12px;border:0;border-radius:6px;background:#0f766e;color:#fff;cursor:pointer">取费追溯</button>
<button id="exp" style="padding:6px 12px;border:0;border-radius:6px;background:#3b82f6;color:#fff;cursor:pointer">一键导出</button></header>
<main><div class="panel"><h3>工程</h3><div id="projects"></div></div>
<div class="panel"><h3 id="bh">清单</h3><table><thead><tr><th>编码</th><th>名称</th><th>单位</th><th>工程量</th><th>合价</th></tr></thead><tbody id="rows"></tbody></table></div>
<div class="panel"><h3>组价方案 / 体检</h3><div id="plans"></div><div id="issues"></div></div></main>
<script>
let cur=null;
async function j(u){const r=await fetch(u);if(!r.ok)throw new Error(await r.text());return r.json()}
async function loadProjects(){const ps=await j('/api/projects');document.getElementById('projects').innerHTML=
 ps.map(p=>'<div class="item" data-id="'+p.id+'">'+p.name+'<span class="muted"> · '+p.bills+' 条</span><span class="del" data-id="'+p.id+'" title="删除" style="float:right;color:#b3261e;cursor:pointer">×</span></div>').join('');
 [...document.querySelectorAll('.item')].forEach(el=>el.onclick=()=>loadProject(el.dataset.id));
 [...document.querySelectorAll('.del')].forEach(el=>el.onclick=async(ev)=>{ev.stopPropagation();if(!confirm('删除工程 '+el.dataset.id+'？'))return;
  await fetch('/api/projects/'+el.dataset.id,{method:'DELETE'});loadProjects()})}
async function loadProject(id){cur=id;const bs=await j('/api/projects/'+id+'/bills');
 const cov=await j('/api/projects/'+id+'/coverage');
 document.getElementById('bh').textContent='清单（'+bs.length+' 条）｜可组价 '+cov.usable+'（'+(cov.usable_ratio*100).toFixed(0)+'%）';
 (function(){const t=cov.bills||1;const set=(el,v)=>{document.getElementById(el).style.width=(100*v/t)+'%';};
  set('cb-h',cov.history);set('cb-s',cov.suggested);set('cb-u',cov.suggested_unpriced);set('cb-g',cov.gap);
  document.getElementById('covbar').style.display='block';
  document.getElementById('covtxt').textContent='历史套法 '+cov.history+'｜推荐可计价 '+cov.suggested+'｜有方案缺价 '+cov.suggested_unpriced+'｜无方案 '+cov.gap;})();
 const prof=await j('/api/projects/'+id+'/profile');
 document.getElementById('profnote').textContent='口径：'+(prof.note||'');
 document.getElementById('rows').innerHTML=bs.map((b,i)=>'<tr data-code="'+b.code+'"><td>'+b.code+'</td><td>'+b.name+'</td><td>'+b.unit+'</td><td>'+(b.qty??'—')+'</td><td>'+(b.amount||'—')+'</td></tr>').join('');
 [...document.querySelectorAll('#rows tr')].forEach(tr=>tr.onclick=()=>showPlans(tr.dataset.code));
 const ck=await j('/api/projects/'+id+'/check');
 document.getElementById('issues').innerHTML='<h3>体检（'+ck.issues.length+'）</h3>'+ck.issues.slice(0,8).map(f=>'<div class="card"><b>'+f.rule+'</b><div class="muted">'+f.code+' '+f.message+'</div></div>').join('');
 if(bs.length) showPlans(bs[0].code)}
async function showPlans(code){const ps=await j('/api/projects/'+cur+'/plans?code='+encodeURIComponent(code));
 document.getElementById('plans').innerHTML='<h3>组价方案</h3>'+(ps.length?ps.map((p,i)=>'<div class="card"><b>方案 '+(i+1)+' · 置信度 '+p.confidence+'</b><div class="muted">'+p.source+'</div>'+
 p.rows.map(r=>'<div class="muted">'+r.quota+' '+r.name+' 含量 '+r.content+'（折算 '+(r.norm??'—')+'）基价 '+r.base+'</div>').join('')+'<div>直接费 '+p.cost+'</div></div>').join(''):'<div class="card muted">无历史套法</div>')}
document.getElementById('imp').onclick=async()=>{const f=document.getElementById('up').files[0];if(!f){alert('先选文件');return}
 const fd=new FormData();fd.append('file',f);fd.append('name',f.name.replace(/\.[^.]+$/,''));
 const r=await fetch('/api/import',{method:'POST',body:fd});const d=await r.json();
 if(!r.ok){alert('导入失败：'+d.detail);return}
 document.getElementById('hdr').textContent='已导入 '+d.bills+' 条 → '+d.id+(d.total?('｜总造价 '+d.total):('｜'+ (d.note||'未计价')));loadProjects()};
async function showSuggest(code){const ed=document.getElementById('ed')?document.getElementById('ed').value:'';
 const r=await j('/api/projects/'+cur+'/suggest?code='+encodeURIComponent(code)+(ed?('&edition='+ed):''));
 let h='<h3>组价方案</h3><div class="card muted">无历史套法'+(r.note?('：'+r.note):'')+'</div>';
 if(r.items&&r.items.length){h+='<div class="card"><b>定额推荐（推荐·待确认）</b>'+
  r.items.map(x=>'<div class="muted">'+x.quota+' '+x.name+' 单位 '+x.unit+' 基价 '+x.base+
 ' 匹配度 '+x.score+(x.reference?' <span style="background:#e5e7eb;color:#6b7280;padding:0 4px;border-radius:3px">异版参照</span>':(x.priceable?' <span style="color:#1b5e20">可计价</span>':' <span style="color:#b3261e">不可计价</span>'))+' <span style="color:#8a97a8">'+(x.src||'')+'</span> '+
 '<a href="#" onclick="attach(\''+code+'\',\''+x.quota+'\');return false" style="color:#0f766e">采用</a></div>').join('')+'</div>'}
 document.getElementById('plans').innerHTML=h}
async function attach(code,quota){const r=await fetch('/api/projects/'+cur+'/attach?code='+encodeURIComponent(code)+'&quota='+encodeURIComponent(quota)+'&content=1',{method:'POST'});
 const d=await r.json();
 let msg='已采用 '+d.quota+'（该清单 '+d.subitems+' 子目）';
 try{const t=await j('/api/projects/'+cur+'/fee-trace');msg+='｜当前总造价 '+t.total+'（Σ校验 '+(t.balanced?'PASS':'FAIL')+'）'}catch(e){}
 document.getElementById('hdr').textContent=msg;}
document.getElementById('cand').onclick=async()=>{const q=prompt('按名称搜索候选（留空列出前 20 条）','');
 const r=await j('/api/quota/candidates?limit=20'+(q?('&q='+encodeURIComponent(q)):''));
 let h='<h3>候选条目（待人工核对，'+r.count+' 条）</h3>';
 h+=r.items.map(x=>'<div class="card"><b>'+x.名称+'</b> <span class="muted">'+x.书+' '+(x.册||'')+'册 p'+x.页+
  ' 单位 '+(x.单位||'—')+'</span> <a href="#" onclick="promote(\''+x.书+'\',\''+encodeURIComponent(x.名称)+'\',\''+
  encodeURIComponent(x.单位||'')+'\',\''+x.编号+'\','+(x.页||0)+');return false" style="color:#0f766e">确认为可用</a></div>').join('');
 document.getElementById('plans').innerHTML=h};
async function promote(book,name,unit,code,page){const r=await fetch('/api/quota/promote?book='+encodeURIComponent(book)+
 '&name='+name+'&unit='+unit+'&code='+encodeURIComponent(code)+'&page='+page,{method:'POST'});
 const d=await r.json(); document.getElementById('hdr').textContent='已升级：'+d.name+'（生产表共 '+d.production_total+' 条）';}
document.getElementById('q').onclick=async()=>{const r=await j('/api/quota-quality');
 let h='<h3>定额库质量（生产 '+r.total_ok+' 条 / 隔离 '+r.total_quarantined+' 条）</h3>'+
  '<table><thead><tr><th>库/版次</th><th>可用</th><th>隔离</th></tr></thead><tbody>'+
  r.books.map(b=>'<tr><td>'+b.book+'</td><td>'+b.ok+'</td><td>'+b.quarantined+'</td></tr>').join('')+
  '</tbody></table>';document.getElementById('plans').innerHTML=h};
document.getElementById('sum').onclick=async()=>{if(!cur)return;const r=await j('/api/projects/'+cur+'/check-summary');
 let h='<h3>体检汇总（'+r.total+' 条清单，'+r.issues+' 个问题）</h3><table><thead><tr><th>规则</th><th>条数</th></tr></thead><tbody>';
 for(const k in r.by_rule){h+='<tr><td>'+k+'</td><td>'+r.by_rule[k]+'</td></tr>'}
 h+='</tbody></table>';document.getElementById('plans').innerHTML=h};
document.getElementById('pipe').onclick=async()=>{if(!cur)return;
 const r=await fetch('/api/projects/'+cur+'/pipeline?formats=xlsx,ods,pdf',{method:'POST'});
 const d=await r.json();document.getElementById('hdr').textContent='总造价 '+d.total+'｜产物 '+d.files.length+' 个：'+d.files.map(f=>f.split('\\').pop()).join('、')};
document.getElementById('trace').onclick=async()=>{if(!cur)return;const t=await j('/api/projects/'+cur+'/fee-trace');
 let h='<h3>取费追溯（Σ='+t.sum+'，总造价 '+t.total+'，差 '+t.diff+'）</h3>';
 h+='<table><thead><tr><th>序号</th><th>费用项</th><th>基数</th><th>费率%</th><th>金额</th></tr></thead><tbody>';
 t.items.forEach(i=>{h+='<tr><td>'+i.seq+'</td><td>'+i.name+'<div class="muted">'+i.note+'</div></td><td>'+(i.base??'—')+'</td><td>'+(i.rate??'—')+'</td><td>'+i.amount+'</td></tr>'});
 h+='</tbody></table>';
 document.getElementById('plans').innerHTML=h};
document.getElementById('exp').onclick=async()=>{if(!cur)return;const r=await fetch('/api/projects/'+cur+'/export',{method:'POST'});const d=await r.json();document.getElementById('hdr').textContent='已导出：'+d.path}
loadProjects();
</script></body></html>"""


_TPL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates", "index.html")


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    """新版工作台（左侧导航 + 页签工作区）；旧版保留在 /classic。"""
    try:
        with open(_TPL, encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return PAGE


@app.get("/classic", response_class=HTMLResponse)
def classic() -> str:
    return PAGE


@app.get("/api/projects")
def api_projects():
    return service.list_projects()


@app.get("/api/projects/{pid}/bills")
def api_bills(pid: str):
    try:
        return service.bills(pid)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.get("/api/projects/{pid}/plans")
def api_plans(pid: str, code: str, k: int = 3):
    return service.plans(pid, code, k)


@app.get("/api/quota/candidates")
def api_quota_candidates(book: str = "", q: str = "", limit: int = 30):
    try:
        return service.quota_candidates(book, q, limit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/quota/promote")
def api_quota_promote(book: str, name: str, unit: str = "", code: str = "",
                      vol: str = "", page: int = 0):
    try:
        return service.quota_promote(book, name, unit, code, vol, page)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/health")
def api_health():
    try:
        return service.health()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/quota-quality")
def api_quota_quality():
    try:
        return service.quota_quality()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/projects/{pid}/profile")
def api_project_profile(pid: str):
    try:
        return service.project_profile(pid)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/projects/{pid}/resources")
def api_resources(pid: str):
    try:
        return service.project_resources(pid)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/projects/{pid}/indicators")
def api_indicators(pid: str, area: float = 0.0):
    try:
        return service.indicators(pid, area)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.put("/api/projects/{pid}/bills/{item_id}")
def api_update_bill(pid: str, item_id: int, fields: dict):
    try:
        return service.update_bill(pid, item_id, fields)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/projects/{pid}/bills")
def api_add_bill(pid: str, code: str, name: str, unit: str = "", qty: float = 0.0,
                 feature: str = ""):
    try:
        return service.add_bill(pid, code, name, unit, qty, feature)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/projects/{pid}/bills/{item_id}")
def api_delete_bill(pid: str, item_id: int):
    try:
        return service.delete_bill(pid, item_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.get("/api/projects/{pid}/bills/{item_id}/subitems")
def api_subitems(pid: str, item_id: int):
    return service.subitems(pid, item_id)


@app.put("/api/projects/{pid}/subitems/{sub_id}")
def api_update_subitem(pid: str, sub_id: int, content: float | None = None,
                       quota: str | None = None):
    try:
        return service.update_subitem(pid, sub_id, content, quota)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/projects/{pid}/tree")
def api_tree(pid: str):
    try:
        return service.project_tree(pid)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/projects/{pid}/measure")
def api_measure(pid: str):
    """措施项目：按费用定额费率计取，暂无逐条数据时返回说明。"""
    import sqlite3 as _sq
    db = service._db(pid)
    con = _sq.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = _sq.Row
    try:
        items = [{"name": r["name"], "base": r["base"], "rate": r["rate"],
                  "amount": r["amount"], "src": r["src"]}
                 for r in con.execute("SELECT name, base, rate, amount, src FROM measure_item")]
    except _sq.OperationalError:
        items = []
    finally:
        con.close()
    return {"items": items, "note": "措施费按费用定额费率计取；单价措施按定额另行组价"}


@app.post("/api/projects/{pid}/other/init")
def api_other_init(pid: str):
    try:
        return service.init_other(pid)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.put("/api/projects/{pid}/other")
def api_other_save(pid: str, rows: list[dict]):
    try:
        return service.save_other(pid, rows)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/projects/{pid}/other")
def api_other(pid: str):
    """其他项目：暂列金额/暂估价/计日工/总承包服务费（含合计）。"""
    try:
        return service.other_items(pid)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/projects/{pid}/coverage")
def api_project_coverage(pid: str):
    try:
        return service.project_coverage(pid)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/projects/{pid}/suggest")
def api_suggest(pid: str, code: str, k: int = 5, edition: str = ""):
    try:
        return service.suggest(pid, code, k, edition)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/projects/{pid}/attach")
def api_attach(pid: str, code: str, quota: str, content: float = 1.0):
    try:
        return service.attach(pid, code, quota, content)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/projects/{pid}/check")
def api_check(pid: str):
    return service.check(pid)


AUDIT_PAGE = """<!doctype html><html lang="zh"><head><meta charset="utf-8"><title>结算审核对比</title>
<style>body{font:14px/1.6 "Microsoft YaHei",sans-serif;margin:0;background:#eef1f5;color:#1f2733}
header{background:#1f2b3a;color:#e8eef6;padding:10px 16px;display:flex;gap:10px;align-items:center}
.wrap{padding:12px}select,button{padding:6px 10px;border-radius:6px;border:1px solid #c9d4e2}
button{background:#3b82f6;color:#fff;border:0;cursor:pointer}
table{width:100%;border-collapse:collapse;background:#fff;border-radius:8px;margin-top:12px;font-size:13px}
th,td{padding:7px 10px;border-bottom:1px solid #f1f4f8;text-align:left}th{background:#f7f9fc;color:#5b6b80}
.k{color:#8a97a8}.ok{color:#1b5e20}.bad{color:#b3261e}</style></head><body>
<header><b>结算审核对比（2017 基价法）</b><span id="sum" class="k"></span></header>
<div class="wrap"><label>送审 <select id="send"></select></label>
<label>审定 <select id="audit"></select></label>
<button id="run">开始对比</button><button id="xls" style="background:#0f766e;margin-left:8px">导出审减表</button>
<table><thead><tr><th>清单编码</th><th>配对依据</th><th>送审</th><th>审定</th><th>审减</th></tr></thead><tbody id="rows"></tbody></table></div>
<script>
async function j(u){const r=await fetch(u);return r.json()}
(async()=>{const ps=await j('/api/projects');const opts=ps.map(p=>'<option value="'+p.id+'">'+p.name+'（'+p.id+'）</option>').join('');
 document.getElementById('send').innerHTML=opts;document.getElementById('audit').innerHTML=opts})();
document.getElementById('xls').onclick=async()=>{const s=document.getElementById('send').value,a=document.getElementById('audit').value;
 const r=await fetch('/api/audit/export?send='+encodeURIComponent(s)+'&audit='+encodeURIComponent(a),{method:'POST'});
 const d=await r.json();document.getElementById('sum').textContent='已导出：'+d.path};
document.getElementById('run').onclick=async()=>{const s=document.getElementById('send').value,a=document.getElementById('audit').value;
 const r=await j('/api/audit?send='+encodeURIComponent(s)+'&audit='+encodeURIComponent(a));
 document.getElementById('sum').textContent='送审 '+r.sum_send+'　审定 '+r.sum_audit+'　审减 '+r.diff_sum+'　校验 '+(r.balanced?'PASS':'FAIL');
 document.getElementById('rows').innerHTML=r.rows.map(x=>'<tr><td>'+x.code+'</td><td class=k>'+(x.basis||'')+'</td><td>'+x.send+'</td><td>'+x.audit+'</td><td>'+x.diff+'</td></tr>').join('')||'<tr><td colspan=5 class=k>两版无差异</td></tr>'};
</script></body></html>"""


@app.get("/audit", response_class=HTMLResponse)
def audit_page() -> str:
    return AUDIT_PAGE


@app.get("/api/audit")
def api_audit(send: str, audit: str):
    try:
        return service.audit_compare(send, audit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.delete("/api/projects/{pid}")
def api_delete_project(pid: str):
    try:
        return service.delete_project(pid)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="工程不存在")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/import")
async def api_import(file: UploadFile = File(...), name: str = Form("")):
    data = await file.read()
    try:
        return service.import_boq(data, file.filename or "upload.xlsx", name or (file.filename or "工程"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/projects/{pid}/pipeline")
def api_pipeline(pid: str, profession: str = "建筑工程", formats: str = "xlsx"):
    try:
        fmts = tuple(x.strip() for x in formats.split(",") if x.strip())
        return service.pipeline(pid, profession, fmts)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/projects/{pid}/check-summary")
def api_check_summary(pid: str):
    try:
        return service.check_summary(pid)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/audit/export-formats")
def api_audit_export_formats(send: str, audit: str, formats: str = "xlsx"):
    try:
        fmts = tuple(x.strip() for x in formats.split(",") if x.strip())
        return service.audit_export_formats(send, audit, fmts)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/audit/export")
def api_audit_export(send: str, audit: str):
    try:
        return {"path": service.audit_export(send, audit)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/projects/{pid}/fee-trace")
def api_fee_trace(pid: str, profession: str = "建筑工程"):
    try:
        return service.fee_trace(pid, profession)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/projects/{pid}/export")
def api_export(pid: str, sheets: str = ""):
    try:
        sel = tuple(x for x in (sheets or "").split(",") if x) or None
        return {"path": service.export(pid, sel)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

# ---------------------------------------------------------------- 造价引擎（多专业 / 单专业）

def _load_tool(fname: str, name: str):
    import importlib.util as _iu
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "tools", "engine", fname)
    spec = _iu.spec_from_file_location(name, path)
    mod = _iu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@app.get("/api/cost/majors")
def api_cost_majors():
    """可选专业与其费率汇总（前端下拉用）。"""
    fe = _load_tool("fee_engine.py", "fee_engine")
    out = []
    for m in fe.MAJORS:
        r = fe.load_rates(m)
        out.append({"专业": m,
                    "规费": round(sum(x["费率"] for x in r.get("规费", [])), 2),
                    "管理费": round(sum(x["费率"] for x in r.get("企业管理费", [])), 2),
                    "利润": round(sum(x["费率"] for x in r.get("利润", [])), 2),
                    "总价措施": round(sum(x["费率"] for x in r.get("总价措施费", [])), 2)})
    return {"专业": out}


@app.post("/api/cost/compute")
async def api_cost_compute(payload: dict):
    """算造价：payload 结构同 project.json（单位工程[] 多专业 / 专业 单专业）。"""
    mod = _load_tool("cost_cli.py", "cost_cli")
    try:
        return mod.run(payload)
    except Exception as e:                                   # noqa: BLE001
        raise HTTPException(status_code=400, detail="造价计算失败：%s" % e) from e

COST_PAGE = r"""<!doctype html><html lang="zh"><head><meta charset="utf-8">
<title>造价计算（多专业）</title>
<style>
body{margin:0;font:14px/1.6 "Microsoft YaHei",sans-serif;background:#eef1f5;color:#1f2733}
header{background:#1f2b3a;color:#e8eef6;padding:10px 16px;display:flex;gap:14px;align-items:center}
header a{color:#9dc4f0;text-decoration:none}
main{padding:14px;max-width:1180px;margin:0 auto}
.card{background:#fff;border-radius:10px;box-shadow:0 1px 3px rgba(20,40,70,.12);padding:14px;margin-bottom:12px}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{border-bottom:1px solid #e6ebf2;padding:6px 8px;text-align:left}
th{background:#f5f8fc;font-weight:600}
input,select{border:1px solid #cfd8e3;border-radius:6px;padding:4px 6px;font:inherit;width:100%}
button{background:#2d6fd1;color:#fff;border:0;border-radius:8px;padding:8px 18px;font:inherit;cursor:pointer}
button.ghost{background:#eef3fb;color:#2d6fd1}
.num{text-align:right;font-variant-numeric:tabular-nums}
.k{color:#5b6b80}
.big{font-size:18px;font-weight:700;color:#1a4d8f}
</style></head><body>
<header><b>造价计算</b><a href="/">返回工作台</a><span class="k" id="hint"></span></header>
<main>
<div class="card" id="demoCard">
  <b>一键演示</b> <span class="k">环境自检 → 全复算对账 → 差额归因 → 造价成果书 → 送审审定对比；任一步失败即停并说清哪一步</span>
  <div style="margin-top:8px"><button onclick="runDemo()">一键演示</button>
    <span class="k" id="dhint">在 out/演示 下产出 造价成果书.xlsx、送审审定对比.xlsx</span></div>
  <div id="dout" style="margin-top:10px"></div>
</div>
<div class="card">
  <div style="display:flex;gap:10px;margin-bottom:10px;flex-wrap:wrap;align-items:end">
    <label>口径
      <select id="std"><option value="2017">2017（江西费用定额）</option><option value="2024">2024（GB/T 50500-2024）</option></select>
    </label>
    <label>计税 <select id="tax"><option>一般计税</option><option>简易计税</option></select></label>
    <label>税率(%) <input id="rate" type="number" step="0.01" placeholder="留空=定额表(11/3)"></label>
    <label>下浮率(%) <input id="down" type="number" step="0.01" value="0"></label>
    <label>让利率(%) <input id="conc" type="number" step="0.01" value="0"></label>
    <label>让利金额 <input id="concAmt" type="number" step="0.01" value="0"></label>
    <span class="k" style="font-size:12px;max-width:220px">税率留空按定额表（2017 一般 11%、简易 3%）；现行增值税 9%，可在此按实际填</span>
    <label>从工程导入 <select id="imp"><option value="">—</option></select></label>
    <button class="ghost" onclick="doImport()">导入</button>
    <label style="white-space:nowrap"><input type="checkbox" id="usip" style="width:auto"> 按信息价换钢价</label>
    <label style="white-space:nowrap"><input type="checkbox" id="usdiff" style="width:auto"> 算材料价差</label>
    <button class="ghost" onclick="addRow()">+ 增加单位工程</button>
    <button onclick="calc()">计算</button>
  </div>
  <table id="tb"><thead><tr><th style="width:22%">单位工程</th><th style="width:24%">专业</th>
  <th>分部分项</th><th>人工费</th><th>机械费</th><th>材料费</th><th>人工费调整</th><th>其他项目</th><th></th></tr></thead>
  <tbody></tbody></table>
</div>
<div class="card">
  <b>工程量计算</b> <span class="k">清单量与定额量可分别算；# 后可写备注</span>
  <div style="display:flex;gap:10px;margin-top:8px;flex-wrap:wrap;align-items:end">
    <label style="flex:2">清单量计算式 <input id="qBill" placeholder="如 3.5*2.4*2 # 首层地面"></label>
    <label style="flex:2">定额量计算式（可空） <input id="qQuota" placeholder="留空则按定额单位系数换算"></label>
    <label style="width:120px">定额单位系数 <input id="qFac" type="number" step="0.01" value="1"></label>
    <button class="ghost" onclick="calcQty()">计算</button>
  </div>
  <div id="qOut" class="k" style="margin-top:8px"></div>
</div>
<div class="card">
  <b>待询价材料填价</b> <span class="k">补价后价差自动可算；含税价 + 平均税率（一般材料 12.75）</span>
  <div style="margin:8px 0"><button class="ghost" onclick="loadPending()">载入待询价清单</button>
    <button class="ghost" onclick="exportInquiry()">导出询价单</button>
    <button onclick="savePrice()">保存补价</button> <span class="k" id="phint"></span></div>
  <div id="pbox" style="max-height:320px;overflow:auto"></div>
</div>
<div class="card">
  <b>材料含税 / 除税换算</b> <span class="k">信息价发布的是含税价；一般计税用除税价，简易计税用含税价</span>
  <div style="display:flex;gap:10px;margin-top:8px;flex-wrap:wrap;align-items:end">
    <label style="flex:1">含税价 <input id="mtP" type="number" step="0.01" value="1000"></label>
    <label style="width:100px">税率% <input id="mtT" type="number" step="0.01" value="13"></label>
    <button class="ghost" onclick="calcTax()">换算</button>
  </div>
  <div id="mtOut" class="k" style="margin-top:8px"></div>
</div>
<div class="card">
  <b>其他项目费</b> <span class="k">暂列金额只计税不参与取费；专业工程暂估价计税时扣除；材料暂估价进综合单价</span>
  <table id="otb" style="margin-top:8px"><thead><tr><th style="width:18%">类别</th><th>名称</th>
  <th class="num">金额</th><th class="num">基数</th><th class="num">费率%</th><th></th></tr></thead><tbody></tbody></table>
  <div style="margin-top:8px"><button class="ghost" onclick="addOther()">+ 增加一项</button>
  <span class="k" id="ohint"></span></div>
</div>
<div class="card" id="bills" style="display:none">
  <b>清单级组价</b> <span class="k" id="bhint"></span>
  <table id="btb" style="margin-top:8px"><thead><tr><th>编码</th><th>名称</th><th>单位</th>
  <th class="num">工程量</th><th class="num">源合价</th><th>定额</th><th></th></tr></thead><tbody></tbody></table>
</div>
<div class="card" id="bout" style="display:none"></div>
<div class="card" id="out" style="display:none"></div>
</main>
<script>
let MAJORS=[];
fetch('/api/projects').then(r=>r.json()).then(d=>{
  const sel=document.getElementById('imp');
  (d['projects']||d||[]).forEach(p=>{
    const id=p.id||p.project_id||p.pid||'';
    if(!id) return;
    const o=document.createElement('option'); o.value=id; o.textContent=(p.name||id).slice(0,32); sel.appendChild(o);
  });
}).catch(()=>{});
fetch('/api/cost/majors').then(r=>r.json()).then(d=>{
  MAJORS=d['专业']||[];
  document.getElementById('hint').textContent='专业 '+MAJORS.length+' 个';
  addRow(); addRow();
  if(typeof addOther==='function') addOther('暂列金额','不可预见费',0);
});
function addRow(name, major){
  const tb=document.querySelector('#tb tbody');
  const tr=document.createElement('tr');
  tr.innerHTML='<td><input value="'+(name||'')+'" placeholder="如 道路工程"></td>'+
   '<td><select>'+MAJORS.map(m=>'<option '+(m['专业']===major?'selected':'')+'>'+m['专业']+'</option>').join('')+'</select></td>'+
   '<td><input class="num" type="number" step="0.01" value="0"></td>'+
   '<td><input class="num" type="number" step="0.01" value="0"></td>'+
   '<td><input class="num" type="number" step="0.01" value="0"></td>'+
   '<td><input class="num" type="number" step="0.01" value="0"></td>'+
   '<td><input class="num" type="number" step="0.01" value="0"></td>'+
   '<td><input class="num" type="number" step="0.01" value="0"></td>'+
   '<td><button class="ghost" onclick="this.closest(\'tr\').remove()">×</button></td>';
  tb.appendChild(tr);
}
function doImport(){
  const pid=document.getElementById('imp').value;
  if(!pid){ alert('先选择工程'); return; }
  fetch('/api/cost/import/'+encodeURIComponent(pid)).then(r=>r.json()).then(d=>{
    if(d['状态']!=='OK'){ alert(d['状态']||'导入失败'); return; }
    const tb=document.querySelector('#tb tbody');
    tb.innerHTML='';
    addRow(d['名称']||pid, '建筑工程');
    const tr=tb.lastElementChild, q=tr.querySelectorAll('input');
    q[1].value=d['分部分项']||0;
    q[2].value=d['人工费']||0;
    q[3].value=d['机械费']||0;
    document.getElementById('hint').textContent=
      '已导入：'+(d['名称']||'')+'（清单 '+d['清单条数']+' 条，定额 '+(d['匹配消耗量定额']||0)+' 条匹配）';
    showBills(d['清单']||[]);
  });
}
function showBills(list){
  const box=document.getElementById('bills'); if(!list.length){ box.style.display='none'; return; }
  box.style.display='block';
  document.getElementById('bhint').textContent='共 '+list.length+' 条，可逐条用定额重算';
  const tb=document.querySelector('#btb tbody'); tb.innerHTML='';
  list.forEach((b,i)=>{
    const tr=document.createElement('tr');
    tr.innerHTML='<td>'+b['编码']+'</td><td>'+b['名称']+'</td><td>'+b['单位']+'</td>'+
      '<td class="num">'+(b['工程量']||0)+'</td><td class="num">'+f(b['合价'])+'</td>'+
      '<td class="k">'+((b['定额']||[]).map(q=>{
        const st=q['前缀状态']||'';
        const tip=q['前缀建议']||((q['候选册']||[]).map(c=>c['前缀']).join('/')||'');
        const cls=st==='ambiguous'?'style="background:#fff3cd"':(st==='suggest'?'style="background:#fff3cd"':'');
        const label=(q['前缀建议']||q['编号'])+(st==='ambiguous'?' ⚠歧义':'');
        return '<span '+cls+' title="'+tip+'">'+label+'</span>';
      }).join(', ')||'—')+'</td>'+
      '<td><button class="ghost" onclick="sugBill('+i+')">推荐</button> '+
      '<button class="ghost" onclick="unitsOf('+i+')">单位</button> '+
      '<button class="ghost" onclick="calcBill('+i+')">试算</button></td>';
    tr.dataset.json=JSON.stringify(b); tb.appendChild(tr);
  });
}
let LAST=null;
function expCost(){
  if(!LAST){ alert('先算一次'); return; }
  fetch('/api/cost/export',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({结果:LAST, 文件名:'造价成果_'+Date.now()+'.xlsx'})})
   .then(r=>r.json()).then(d=>{
     if(d['状态']==='OK') alert('已导出：'+d['路径']); else alert('导出失败：'+(d['detail']||''));
   }).catch(e=>alert('导出失败：'+e));
}
const OTHERS=['暂列金额','材料暂估价','专业工程暂估价','计日工','总承包服务费','其他'];
function addOther(kind,name,amt,base,rate){
  const tb=document.querySelector('#otb tbody');
  const tr=document.createElement('tr');
  tr.innerHTML='<td><select>'+OTHERS.map(k=>'<option '+(k===kind?'selected':'')+'>'+k+'</option>').join('')+'</select></td>'+
   '<td><input value="'+(name||'')+'"></td>'+
   '<td><input class="num" type="number" step="0.01" value="'+(amt||0)+'"></td>'+
   '<td><input class="num" type="number" step="0.01" value="'+(base||0)+'"></td>'+
   '<td><input class="num" type="number" step="0.01" value="'+(rate||0)+'"></td>'+
   '<td><button class="ghost" onclick="this.closest(\'tr\').remove()">×</button></td>';
  tb.appendChild(tr);
}
function otherItems(){
  return [...document.querySelectorAll('#otb tbody tr')].map(tr=>{
    const q=tr.querySelectorAll('input'), k=tr.querySelector('select').value;
    const amt=+q[1].value||0, base=+q[2].value||0, rate=+q[3].value||0;
    const o={类别:k, 名称:q[0].value||k};
    if(base&&rate){ o.基数=base; o.费率=rate; } else { o.金额=amt; }
    return o;
  });
}
let PENDING=[];
function loadPending(){
  document.getElementById('phint').textContent='载入中…';
  fetch('/api/cost/pending-materials?limit=200').then(r=>r.json()).then(d=>{
    PENDING=d['明细']||[];
    document.getElementById('phint').textContent=
      '抽样 '+d['抽样子目']+' 子目，待询价 '+d['待询价材料种数']+' 种';
    let h='<table><thead><tr><th>材料</th><th>单位</th><th class="num">涉及子目</th>'+
          '<th class="num">定额基准价</th><th style="width:120px">含税价</th>'+
          '<th style="width:100px">税率%</th><th>建议</th></tr></thead><tbody>';
    PENDING.forEach((x,i)=>{
      h+='<tr><td>'+x['材料']+'</td><td>'+x['单位']+'</td>'+
         '<td class="num">'+x['涉及子目数']+'</td>'+
         '<td class="num">'+f(x['定额基准价低'])+'</td>'+
         '<td><input type="number" step="0.01" data-i="'+i+'" class="mp"></td>'+
         '<td><input type="number" step="0.01" value="12.75" data-i="'+i+'" class="mt"></td>'+
         '<td class="k">'+(x['建议']||'')+'</td></tr>';
    });
    h+='</tbody></table>';
    document.getElementById('pbox').innerHTML=h;
  }).catch(e=>document.getElementById('phint').textContent='载入失败：'+e);
}
function exportInquiry(){
  if(!PENDING.length){ alert('先点「载入待询价清单」'); return; }
  fetch('/api/cost/inquiry-sheet',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({材料:PENDING, 文件名:'材料询价单_'+Date.now()+'.xlsx',
                             项目名称:document.getElementById('imp').value||''})})
   .then(r=>r.json()).then(d=>{
     if(d['状态']==='OK') document.getElementById('phint').textContent=
       '询价单已生成（'+d['行数']+' 行）：'+d['路径'];
     else alert('生成失败：'+(d['detail']||''));
   }).catch(e=>alert('生成失败：'+e));
}
function savePrice(){
  const ps=[...document.querySelectorAll('input.mp')];
  const ts=[...document.querySelectorAll('input.mt')];
  const items=[];
  ps.forEach((p,i)=>{
    const v=+p.value;
    if(!v) return;
    const x=PENDING[+p.dataset.i];
    items.push({材料:x['材料'],单位:x['单位'],含税价:v,
                税率:+ts[i].value||12.75,来源:'界面录入'});
  });
  if(!items.length){ alert('先填含税价'); return; }
  fetch('/api/cost/manual-price',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({材料:items})})
   .then(r=>r.json()).then(d=>{
     document.getElementById('phint').textContent='已保存 '+d['已录入']+' 条，累计 '+d['统计']['已补价材料']+' 条';
   }).catch(e=>alert('保存失败：'+e));
}
function calcTax(){
  const p=+document.getElementById('mtP').value||0;
  const t=document.getElementById('mtT').value||'13%';
  fetch('/api/cost/material-tax?price='+p+'&tax='+encodeURIComponent(t)+'&mode='+
        encodeURIComponent(document.getElementById('tax').value))
   .then(r=>r.json()).then(d=>{
     document.getElementById('mtOut').innerHTML=
       '含税 <b>'+f(d['含税价'])+'</b>　除税 <b>'+f(d['除税价'])+'</b>　'+
       '当前口径采用 <b>'+d['采用']+' '+f(d['采用单价'])+'</b><br>'+
       '<span class="k">'+d['税基口径']+'</span>';
   }).catch(e=>document.getElementById('mtOut').textContent='换算失败：'+e);
}
function calcQty(){
  const body={清单式:document.getElementById('qBill').value,
              定额式:document.getElementById('qQuota').value,
              定额单位系数:+document.getElementById('qFac').value||1};
  fetch('/api/cost/qty',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
   .then(r=>r.json()).then(d=>{
     const b=d['清单量']||d, q=d['定额量'];
     let h='清单量 <b>'+(b['结果']==null?'—':b['结果'])+'</b>';
     if(b['计算式']) h+='（'+b['计算式']+'）';
     if(b['备注']) h+=' <span class="k">#'+b['备注']+'</span>';
     if(b['状态']&&b['状态']!=='OK') h+=' <span style="color:#c00">'+b['状态']+'</span>';
     if(q){ h+='　定额量 <b>'+(q['结果']==null?'—':q['结果'])+'</b>';
            if(q['计算式']) h+='（'+q['计算式']+'）'; }
     document.getElementById('qOut').innerHTML=h;
   }).catch(e=>document.getElementById('qOut').textContent='计算出错：'+e);
}
function sugBill(i){
  const tr=document.querySelectorAll('#btb tbody tr')[i];
  const b=JSON.parse(tr.dataset.json);
  const pre=b['建议前缀']||'';
  fetch('/api/cost/suggest?name='+encodeURIComponent(b['名称'])+'&prefix='+encodeURIComponent(pre)+'&topk=5')
   .then(r=>r.json()).then(d=>{
     const o=document.getElementById('bout'); o.style.display='block';
     let h='<b>'+b['名称']+'</b> 的定额候选（'+ (d['专业前缀']||'全部') +'）<br>';
     h+='<table style="margin-top:8px"><thead><tr><th>相似度</th><th>编号</th><th>名称</th><th>单位</th><th></th></tr></thead><tbody>';
     (d['候选']||[]).forEach(c=>{
       h+='<tr><td class="num">'+c['相似度']+'</td><td>'+c['编号']+'</td><td>'+c['名称']+'</td><td>'+c['单位']+
          '</td><td><button class="ghost" onclick="pickQuota(\''+c['编号']+'\')">用这条</button></td></tr>';
     });
     h+='</tbody></table><div class="k">相似度仅作提示，需人工确认子目与单位</div>';
     o.innerHTML=h;
   }).catch(e=>alert('推荐失败：'+e));
}
let PICKED=null;
function pickQuota(code){ PICKED=code; alert('已选中 '+code+'，点「试算」将用该定额'); }
function unitsOf(i){
  const tr=document.querySelectorAll('#btb tbody tr')[i];
  const b=JSON.parse(tr.dataset.json);
  fetch('/api/cost/units?name='+encodeURIComponent(b['名称']))
   .then(r=>r.json()).then(d=>{
     const o=document.getElementById('bout'); o.style.display='block';
     const us=d['单位选项']||[];
     let h='<b>'+b['名称']+'</b> 的可选计量单位（当前：'+(b['单位']||'—')+'，共 '+us.length+' 个）<br>';
     if(!us.length){ h+='<span class="k">历史清单库中未找到该名称的其他单位</span>'; }
     else{
       h+='<table style="margin-top:8px"><thead><tr><th>单位</th><th>类型</th><th>所属规范</th><th>计量规则</th></tr></thead><tbody>';
       us.forEach(u=>{ h+='<tr'+(u['单位']===b['单位']?' style="background:#eef7ee"':'')+'><td>'+u['单位']+'</td><td>'+u['类型']+'</td><td class="k">'+u['规范']+'</td><td class="k">'+(u['计量规则']||'')+'</td></tr>'; });
       h+='</tbody></table><div class="k">换单位会改变工程量口径，须同步改计算式</div>';
     }
     o.innerHTML=h;
   }).catch(e=>alert('查询失败：'+e));
}
function calcBill(i){
  const tr=document.querySelectorAll('#btb tbody tr')[i];
  const b=JSON.parse(tr.dataset.json);
  const quotas=(b['定额']||[]).filter(q=>q['编号']).map(q=>{
    const r={编号:q['前缀建议']||q['编号'], book:'2004'};
    // 定额量比例：源表给了定额工程量则按 定额量/清单量 折算系数
    const qq=parseFloat(q['工程量']);
    if(!isNaN(qq) && b['工程量']){ r['系数']=+(qq/(+b['工程量'])).toFixed(6); }
    return r;
  });
  if(!quotas.length){ alert('该清单没有关联定额'); return; }
  fetch('/api/cost/bill',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({清单:{名称:b['名称'],单位:b['单位'],工程量:b['工程量']},定额:quotas,管理费率:8,利润率:5,
      按信息价:document.getElementById('usip').checked,
      算价差:document.getElementById('usdiff').checked})})
   .then(r=>r.json()).then(d=>{
     const o=document.getElementById('bout'); o.style.display='block';
     let h='<b>'+b['名称']+'</b> 清单量 '+(b['工程量']||0)+b['单位']+'<br>';
     h+='定额合价 <b>'+f(d['定额合价'])+'</b>｜综合单价 <b>'+f(d['综合单价'])+'</b>｜源表合价 '+f(b['合价'])+'<br>';
     if(d['换价材料数']) h+='<div class="k">已按信息价替换 '+d['换价材料数']+' 种钢材单价</div>';
     if(d['材料价差']){ h+='<div class="k">材料价差 '+f(d['材料价差'])+'（只计税金）</div>';
       if((d['价差明细']||[]).length){ h+='<table style="margin-top:6px"><thead><tr><th>材料</th><th class="num">基准价</th><th class="num">信息价</th><th class="num">价差</th><th>状态</th></tr></thead><tbody>';
         d['价差明细'].forEach(x=>{ h+='<tr><td>'+x['材料']+'</td><td class="num">'+f(x['定额基准价'])+'</td><td class="num">'+f(x['信息价'])+'</td><td class="num">'+f(x['价差金额'])+'</td><td class="k">'+(x['状态']||'')+'</td></tr>'; });
         h+='</tbody></table>'; } }
     if(d['工程总造价']!=null){ LAST=d; h+='<div style="margin-top:8px"><button class="ghost" onclick="expCost()">导出 Excel</button></div>'; }
     if((d['风险提示']||[]).length){
       h+='<div style="background:#fff3cd;border-radius:6px;padding:6px 8px;margin-top:6px">'+
          '⚠ '+d['风险提示'].map(w=>w['提示']+(w['册数']?('（'+w['册数']+' 册）'):'')+
          (w['基价区间']&&w['基价区间'][0]?' 基价 '+f(w['基价区间'][0])+'~'+f(w['基价区间'][1]):'')).join('；')+
          ' —— 建议用带前缀编号（如 SZ17-3-3-23）消除歧义</div>';
     }
     h+='<table style="margin-top:8px"><thead><tr><th>定额</th><th>状态</th><th class="num">合价</th></tr></thead><tbody>';
     (d['步骤']||[]).forEach(st=>{ h+='<tr><td>'+st['定额']+'</td><td>'+st['状态']+'</td><td class="num">'+f(st['合价'])+'</td></tr>'; });
     h+='</tbody></table>';
     if(b['合价'] && d['定额合价']){
       const ratio=(d['定额合价']/b['合价']).toFixed(3);
       h+='<div class="k" style="margin-top:6px">定额合价/源表合价 = '+ratio+
          '（显著小于 1 常见于金属构件等「主材另计」子目，需补主材费后再比）</div>';
     }
     o.innerHTML=h;
   }).catch(e=>alert('试算失败：'+e));
}
function rows(){
  return [...document.querySelectorAll('#tb tbody tr')].map(tr=>{
    const q=tr.querySelectorAll('input'), sel=tr.querySelector('select');
    return {单位工程:q[0].value||'单位工程', 专业:sel.value,
      分部分项:+q[1].value||0, 人工费:+q[2].value||0, 机械费:+q[3].value||0,
      材料费:+q[4].value||0, 人工费调整:+q[5].value||0, 其他项目:+q[6].value||0};
  });
}
function f(x){ return (x==null?'-':(+x).toLocaleString('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2})); }
function calc(){
  const body={标准:document.getElementById('std').value, 计税:document.getElementById('tax').value,
    下浮率:+document.getElementById('down').value||0,
    让利率:+document.getElementById('conc').value||0,
    让利金额:+document.getElementById('concAmt').value||0, 单位工程:rows(),
    其他项目:typeof otherItems==='function'?otherItems():[]};
  const rr=document.getElementById('rate').value;
  if(rr) body.税率=+rr;
  fetch('/api/cost/compute',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
   .then(r=>r.json()).then(d=>{
     const o=document.getElementById('out'); o.style.display='block';
     let h='<div class="big">工程总造价 '+f(d['费用合计']||d['工程总造价'])+' 元</div>';
     if(d['下浮后总造价']!=null) h+='<div class="k">下浮 '+(d['下浮率%']||0)+'% 后 '+f(d['下浮后总造价'])+' 元</div>';
     if(d['让利金额']) h+='<div class="k">让利 '+f(d['让利金额'])+' 元 → 让利后 '+f(d['让利后总造价'])+' 元</div>';
     h+='<table style="margin-top:10px"><tbody>';
     [['分部分项','分部分项'],['单价措施(脚手架/模板/垂直运输)','单价措施合计'],
      ['组织措施(安全文明/临设等)','组织措施合计'],['总价措施费','总价措施费'],['其他项目','其他项目'],
      ['企业管理费','企业管理费'],['利润','利润'],['规费','规费'],
      ['计税扣除(专业暂估)','计税扣除'],['税前工程造价','税前工程造价'],['税金','税金']].forEach(([k,kk])=>{
        if(d[kk]!=null) h+='<tr><td class="k">'+k+'</td><td class="num">'+f(d[kk])+'</td></tr>';
      });
     h+='</tbody></table>';
     if(d['分专业']){ h+='<table style="margin-top:12px"><thead><tr><th>单位工程</th><th>专业</th><th>分部分项</th><th>规费</th><th>管理费</th><th>税前</th></tr></thead><tbody>';
       d['分专业'].forEach(p=>{ h+='<tr><td>'+p['单位工程']+'</td><td>'+p['专业']+'</td><td class="num">'+f(p['分部分项'])+'</td><td class="num">'+f(p['规费'])+'</td><td class="num">'+f(p['企业管理费'])+'</td><td class="num">'+f(p['税前工程造价'])+'</td></tr>'; });
       h+='</tbody></table>'; }
     o.innerHTML=h;
   }).catch(e=>{ document.getElementById('out').style.display='block';
     document.getElementById('out').textContent='计算失败：'+e; });
}
function runDemo(){
  const o=document.getElementById('dout');
  o.innerHTML='<span class="k">跑演示中…（五步串跑，通常 1 秒内）</span>';
  document.getElementById('dhint').textContent='正在跑：自检 → 对账 → 归因 → 成果书 → 对比';
  fetch('/api/cost/demo',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})
   .then(r=>r.json()).then(d=>{
     if(d.detail){ o.textContent='演示失败：'+d.detail;
       document.getElementById('dhint').textContent='演示中断'; return; }
     let h='<div class="big">'+(d['全绿']?'✔ 全绿':'✘ 未全绿')+'　耗时 '+(d['耗时秒']||0)+' 秒</div>';
     h+='<table style="margin-top:8px"><thead><tr><th style="width:96px">步骤</th>'+
        '<th style="width:88px">状态</th><th>结论 / 产物</th></tr></thead><tbody>';
     (d['步骤']||[]).forEach(s=>{
       h+='<tr><td>'+s['步骤']+'</td><td>'+(s['状态']==='OK'?'OK':'<b style="color:#b91c1c">FAIL</b>')+
          '</td><td>'+s['摘要']+
          (s['产物']?'<div class="k">产物：'+s['产物']+'</div>':'')+'</td></tr>';
     });
     h+='</tbody></table>';
     h+='<div class="k" style="margin-top:6px">演示目录：'+(d['目录']||'')+
        '（到该目录直接打开两份 xlsx；数字是什么就是什么，跑不出绿色就是链上有问题）</div>';
     o.innerHTML=h;
     document.getElementById('dhint').textContent=(d['全绿']?'五步全绿':'在第 '+(d['步骤']||[]).length+' 步停下');
   }).catch(e=>{ o.textContent='演示请求失败：'+e;
     document.getElementById('dhint').textContent='演示中断'; });
}
</script></body></html>"""


@app.post("/api/cost/bill")
async def api_cost_bill(payload: dict):
    """清单级组价：一条清单 + 若干定额 → 综合单价（含换算）。

    payload = {"清单": {"名称","单位","工程量"}, "定额": [{"编号","book","系数","swaps"}]}
    """
    mod = _load_tool("assemble.py", "assemble")
    bill = dict(payload.get("清单") or {})
    if payload.get("算价差"):
        bill["算价差"] = True
    quotas = payload.get("定额") or []
    if not quotas:
        raise HTTPException(status_code=400, detail="至少给一条定额")
    # 可选：按省信息价替换钢材类材料单价（单位与倍数双守卫）
    if payload.get("按信息价"):
        try:
            bt = _load_tool("batch_trial.py", "batch_trial")
            ov = bt._steel_overrides(quotas)
            if ov:
                for q in quotas:
                    q["swaps"] = (q.get("swaps") or []) + [{"规则": "材料换价", "参数": ov}]
                payload["_换价材料数"] = len(ov)
        except Exception:                                    # noqa: BLE001
            pass
    try:
        res = mod.assemble_multi(bill, quotas,
                                 rate_manage=float(payload.get("管理费率", 0) or 0),
                                 rate_profit=float(payload.get("利润率", 0) or 0))
        if payload.get("_换价材料数"):
            res["换价材料数"] = payload["_换价材料数"]
        return res
    except Exception as e:                                   # noqa: BLE001
        raise HTTPException(status_code=400, detail="清单组价失败：%s" % e) from e


@app.get("/api/cost/material-tax")
def api_material_tax(price: float = 0.0, tax: str = "13%", mode: str = "一般计税"):
    """单个材料含税/除税换算（税率可任意给）。"""
    mod = _load_tool("material_tax.py", "material_tax")
    return mod.pick_price(price, tax, mode) | {"税基口径": mod.tax_base_note(mode)}


@app.post("/api/cost/material-tax/batch")
async def api_material_tax_batch(payload: dict):
    """批量材料含税/除税换算，返回两口径合计。"""
    mod = _load_tool("material_tax.py", "material_tax")
    return mod.summarize(payload.get("材料") or [], payload.get("计税方式") or "一般计税")


@app.get("/api/cost/other-kinds")
def api_other_kinds():
    """其他项目费可选类别与计税口径。"""
    mod = _load_tool("other_items.py", "other_items")
    return {"类别": list(mod.KINDS), "口径": mod.build([])["说明"]}


@app.post("/api/cost/demo")
async def api_cost_demo(payload: dict | None = None):
    """一键演示：环境自检 → 对账 → 归因 → 成果书 → 送审审定对比（任一步失败即停）。"""
    from tools.demo_week import run as run_demo       # 延迟导入：页面启动不为演示链买单
    body = payload or {}
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    demo_dir = str(body.get("目录") or os.path.join(root, "out", "演示"))
    try:
        result = run_demo(demo_dir)
    except Exception as e:                                # noqa: BLE001
        raise HTTPException(status_code=400, detail="演示失败：%s" % e) from e
    return dict(result, 目录=demo_dir)


@app.get("/api/cost/pending-materials")
def api_pending_materials(limit: int = 200):
    """待询价材料清单（按涉及子目数降序）。"""
    mod = _load_tool("pending_materials.py", "pending_materials")
    try:
        r = mod.collect(limit)
        return {"抽样子目": r["抽样子目"], "待询价材料种数": r["待询价材料种数"],
                "明细": r["明细"][:200]}
    except Exception as e:                                   # noqa: BLE001
        raise HTTPException(status_code=400, detail="取待询价清单失败：%s" % e) from e


@app.post("/api/cost/inquiry-sheet")
async def api_inquiry_sheet(payload: dict):
    """导出材料询价单（A4 一页纸，可直接发供应商）。"""
    mod = _load_tool("inquiry_sheet.py", "inquiry_sheet")
    rows = payload.get("材料")
    if not rows:
        try:
            rows = mod.gather(int(payload.get("抽样子目") or 300))
        except Exception as e:                               # noqa: BLE001
            raise HTTPException(status_code=400, detail="取待询价清单失败：%s" % e) from e
    name = str(payload.get("文件名") or "材料询价单.xlsx")
    if not name.endswith(".xlsx"):
        name += ".xlsx"
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "out", "造价成果", name)
    try:
        path = mod.export(rows, out, project=str(payload.get("项目名称") or ""))
        return {"状态": "OK", "路径": path, "行数": len(rows)}
    except Exception as e:                                   # noqa: BLE001
        raise HTTPException(status_code=400, detail="询价单生成失败：%s" % e) from e


@app.post("/api/cost/manual-price")
async def api_manual_price(payload: dict):
    """录入人工补价（含税价 + 税率），价差计算将优先使用。"""
    mod = _load_tool("manual_price.py", "manual_price")
    items = payload.get("材料") or []
    if not items:
        raise HTTPException(status_code=400, detail="缺少材料列表")
    try:
        n = mod.upsert(items)
        return {"状态": "OK", "已录入": n, "统计": mod.stats()}
    except Exception as e:                                   # noqa: BLE001
        raise HTTPException(status_code=400, detail="补价录入失败：%s" % e) from e


@app.post("/api/cost/price-diff")
async def api_price_diff(payload: dict):
    """材料价差：支持除税/含税口径与价格期间（决定平均税率版本）。"""
    mod = _load_tool("price_diff_table.py", "price_diff_table")
    try:
        return mod.build_diff(payload.get("子目") or [],
                              {k: float(v) for k, v in (payload.get("量") or {}).items()},
                              book=payload.get("book") or "2017",
                              quota_price_basis=payload.get("口径") or "除税",
                              period=payload.get("期间") or "")
    except Exception as e:                                   # noqa: BLE001
        raise HTTPException(status_code=400, detail="价差计算失败：%s" % e) from e


@app.post("/api/cost/material-source")
async def api_material_source(payload: dict):
    """材料价格来源判定：定额价/信息价/主材认价/甲供/甲指定乙购。"""
    mod = _load_tool("material_source.py", "material_source")
    try:
        return mod.summarize(payload.get("材料") or [])
    except Exception as e:                                   # noqa: BLE001
        raise HTTPException(status_code=400, detail="材料来源判定失败：%s" % e) from e


@app.get("/api/cost/units")
def api_cost_units(name: str = ""):
    """清单项可选计量单位（含所属规范与计量规则）。"""
    if not name:
        raise HTTPException(status_code=400, detail="缺少清单名称")
    mod = _load_tool("unit_options.py", "unit_options")
    us = mod.lookup_units(name)
    for u in us:
        info = mod.unit_info(u["单位"])
        u["基本单位"] = info["基本单位"]
        u["系数"] = info["系数"]
        u["需换算系数"] = bool(info.get("需换算系数"))
    return {"清单": name, "单位选项": us}


@app.post("/api/cost/qty")
async def api_cost_qty(payload: dict):
    """工程量计算式求值：清单量与定额量可分别算。"""
    mod = _load_tool("quantity_expr.py", "quantity_expr")
    try:
        if payload.get("定额式") is not None or payload.get("定额单位系数"):
            return mod.dual_qty(str(payload.get("清单式") or ""),
                                str(payload.get("定额式") or ""),
                                float(payload.get("定额单位系数") or 1))
        return mod.evaluate(str(payload.get("式") or ""))
    except Exception as e:                                   # noqa: BLE001
        raise HTTPException(status_code=400, detail="计算式解析失败：%s" % e) from e


@app.post("/api/cost/export")
async def api_cost_export(payload: dict):
    """把造价结果导出 xlsx（造价汇总 / 分专业 / 清单明细 / 措施明细）。"""
    mod = _load_tool("cost_report.py", "cost_report")
    result = payload.get("结果") or {}
    name = str(payload.get("文件名") or "造价成果.xlsx")
    if not name.endswith(".xlsx"):
        name += ".xlsx"
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "out", "造价成果", name)
    try:
        path = mod.export(result, out)
        return {"状态": "OK", "路径": path}
    except Exception as e:                                   # noqa: BLE001
        raise HTTPException(status_code=400, detail="导出失败：%s" % e) from e


@app.get("/api/cost/suggest")
def api_cost_suggest(name: str = "", prefix: str = "", topk: int = 5):
    """按清单名称在指定专业册里推荐定额候选（含相似度，不自动采用）。"""
    if not name:
        raise HTTPException(status_code=400, detail="缺少清单名称")
    mod = _load_tool("suggest_quota.py", "suggest_quota")
    return {"清单": name, "专业前缀": prefix, "候选": mod.suggest(name, prefix, topk)}


@app.post("/api/cost/apply-prefix")
async def api_apply_prefix(payload: dict):
    """把清单里 suggest / duplicate 状态的定额编号批量替换为带前缀编号（ambiguous 不动）。"""
    quotas = payload.get("定额") or []
    changed, skipped = [], []
    for q in quotas:
        st = q.get("前缀状态")
        sug = q.get("前缀建议")
        if st in ("suggest", "duplicate") and sug:
            changed.append({"原编号": q.get("编号"), "新编号": sug, "状态": st})
        elif st == "ambiguous":
            skipped.append({"编号": q.get("编号"), "原因": "多册不同子目，需人工指定"})
    return {"已替换": changed, "未处理": skipped, "替换数": len(changed)}


@app.get("/api/cost/import/{pid}")
def api_cost_import(pid: str):
    """从工程库导入取费基数（分部分项、人工费、机械费）。"""
    return service.project_cost_basis(pid)


@app.get("/cost", response_class=HTMLResponse)
def cost_page():
    """造价计算页：多专业 / 单专业、2017 / 2024 口径。"""
    return COST_PAGE
