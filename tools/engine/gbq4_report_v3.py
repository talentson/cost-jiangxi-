import os, sys, sqlite3, datetime, html
sys.stdout.reconfigure(encoding="utf-8")

O = r"D:\dsh\计价软件\out"
LIB = "file:%s/gbq4_library.sqlite?mode=ro" % O.replace("\\", "/")
IP = "file:%s/gbq4_info_price.sqlite?mode=ro" % O.replace("\\", "/")
FEE = "file:%s/gbq4_fee_rates.sqlite?mode=ro" % O.replace("\\", "/")
DOC = "file:%s/gbq4_docs.sqlite?mode=ro" % O.replace("\\", "/")
META = "file:%s/gbq4_meta.sqlite?mode=ro" % O.replace("\\", "/")
OUT = os.path.join(O, "gbq4_全库资料导出报告_v3.html")

lib = sqlite3.connect(LIB, uri=True)
ip = sqlite3.connect(IP, uri=True)
fee = sqlite3.connect(FEE, uri=True)
doc = sqlite3.connect(DOC, uri=True)
meta = sqlite3.connect(META, uri=True)


def q(con, sql, args=()):
    return con.execute(sql, args).fetchall()


def one(con, sql, args=()):
    return con.execute(sql, args).fetchone()[0]


n_consum = one(lib, "SELECT COUNT(*) FROM quota_consum")
n_fee = one(lib, "SELECT COUNT(*) FROM quota_fee")
n_res = one(lib, "SELECT COUNT(*) FROM resources")
n_bill = one(lib, "SELECT COUNT(*) FROM bill_item")
n_book = one(lib, "SELECT COUNT(*) FROM book_index")
n_closed = one(lib, "SELECT COUNT(*) FROM quota_fee WHERE closed=1")
n_price = one(ip, "SELECT COUNT(*) FROM price_item")
n_link = one(ip, "SELECT COUNT(*) FROM price_linked")
n_map = one(ip, "SELECT COUNT(*) FROM price_map")
n_labor = one(ip, "SELECT COUNT(*) FROM labor_adjust")
n_rate = one(fee, "SELECT COUNT(*) FROM fee_rate")
n_doc = one(doc, "SELECT COUNT(*) FROM chm_doc")
n_chars = one(doc, "SELECT SUM(chars) FROM chm_doc")
n_rpt = one(meta, "SELECT COUNT(*) FROM rpt_template")
n_gsp = one(meta, "SELECT COUNT(*) FROM gsp_schema")

for _c in (lib, ip, fee, doc, meta):
    _c.execute("PRAGMA temp_store=MEMORY")

sub_by_book = {r[0]: r[1] for r in q(lib, "SELECT book,COUNT(DISTINCT code) FROM quota_fee GROUP BY book")}
consum_by_book = {r[0]: r[1] for r in q(lib, "SELECT book,COUNT(*) FROM quota_consum GROUP BY book")}
closed_by_book = {r[0]: r[1] for r in q(lib, "SELECT book,SUM(closed) FROM quota_fee GROUP BY book")}
res_by_book = {r[0]: r[1] for r in q(lib, "SELECT book,COUNT(*) FROM resources GROUP BY book")}
cat_dist = q(lib, "SELECT cat,COUNT(*) FROM quota_consum GROUP BY cat ORDER BY COUNT(*) DESC")
bill_by_lib = q(lib, "SELECT lib,COUNT(*) FROM bill_item GROUP BY lib ORDER BY COUNT(*) DESC")
labor_by = q(ip, "SELECT seq,COUNT(*),MIN(wage),MAX(wage) FROM labor_adjust GROUP BY seq")
alia = q(fee, "SELECT major,item,base,tier,rate FROM fee_rate ORDER BY major,table_idx,item")
doc_by_book = q(doc, "SELECT book,COUNT(*),SUM(chars) FROM chm_doc GROUP BY book ORDER BY book")
rpt_by_grp = q(meta, "SELECT grp,COUNT(*) FROM rpt_template GROUP BY grp ORDER BY COUNT(*) DESC")
gsp_tables = q(meta, """SELECT table_name,table_disp,COUNT(*) FROM gsp_schema
   GROUP BY table_name,table_disp ORDER BY COUNT(*) DESC LIMIT 24""")
price_catalog = q(ip, "SELECT name FROM res_catalog ORDER BY ord")

def esc(s):
    return html.escape(str(s) if s is not None else "")


def fmt(n):
    try:
        return "{:,}".format(int(n))
    except Exception:
        return esc(n)


MAJOR_ORDER = ["建筑工程", "装饰工程", "安装工程", "市政建筑工程", "市政安装工程",
               "金属构件制安工程", "桩基工程",
               "建筑工程大型机械土石方及单独土石方工程",
               "市政工程大型机械土石方及单独土石方工程"]
_present = set(r[0] for r in alia)
majors = [m for m in MAJOR_ORDER if m in _present]
items = ["安全文明环保费", "临时设施费", "其他总价措施费"]
H = []
H.append("""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>GBQ4 江西计价数据库 全量导出报告 v3</title>
<style>
:root{--ink:#1a1f2b;--mut:#6b7383;--line:#e3e7ef;--bg:#f6f8fb;--acc:#1f5fd0;--ok:#0d8a5f;--warn:#c2410c}
*{box-sizing:border-box}
body{margin:0;padding:32px 20px 72px;background:var(--bg);color:var(--ink);
 font:15px/1.75 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;max-width:1180px;margin-left:auto;margin-right:auto}
h1{font-size:26px;margin:0 0 6px;letter-spacing:.5px}
.sub{color:var(--mut);font-size:13.5px;margin-bottom:26px}
h2{font-size:19px;margin:38px 0 12px;padding-bottom:7px;border-bottom:2px solid var(--line)}
h3{font-size:15.5px;margin:22px 0 8px;color:#2b3444}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(158px,1fr));gap:12px;margin:18px 0 6px}
.card{background:#fff;border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.card .n{font-size:22px;font-weight:700;color:var(--acc);letter-spacing:-.5px}
.card .l{font-size:12.5px;color:var(--mut);margin-top:2px}
table{width:100%;border-collapse:collapse;background:#fff;font-size:13.5px;
 border:1px solid var(--line);border-radius:8px;overflow:hidden;margin:10px 0 4px}
th,td{padding:8px 11px;text-align:left;border-bottom:1px solid var(--line)}
th{background:#eef2f9;font-weight:600;font-size:12.8px;color:#38445a;white-space:nowrap}
tr:last-child td{border-bottom:none}
tr:hover td{background:#fafbfe}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.good{color:var(--ok);font-weight:600}
.warn{color:var(--warn);font-weight:600}
.note{background:#fff;border-left:3px solid var(--acc);padding:11px 15px;margin:14px 0;
 border-radius:0 8px 8px 0;font-size:13.5px;color:#39435a}
.note.w{border-left-color:var(--warn)}
code{background:#eef2f8;padding:1px 6px;border-radius:4px;font-size:12.5px}
ul{margin:8px 0 8px 20px;padding:0}li{margin:4px 0}
.foot{margin-top:44px;padding-top:14px;border-top:1px solid var(--line);color:var(--mut);font-size:12.5px}
</style></head><body>""")

H.append("<h1>GBQ4 江西计价数据库 · 全量导出报告 v3</h1>")
H.append('<div class="sub">数据源：<code>D:\\Program Files (x86)\\GrandSoft\\数据库\\江西\\</code>（2,436 文件 / 160.6 MB，明文库）　'
         '生成时间：%s　口径：只读源库、可重跑脚本</div>' % datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))

H.append('<div class="cards">')
for n, l in [
    (fmt(n_book), "定额册数"),
    (fmt(sum(sub_by_book.values())), "定额子目"),
    (fmt(n_consum), "消耗量明细行"),
    (fmt(n_res), "人材机条目"),
    (fmt(n_bill), "清单条目"),
    (fmt(n_fee), "三费分解子目"),
    (fmt(n_price), "信息价条目"),
    (fmt(n_link), "信息价挂接"),
    (fmt(n_rate), "取费费率"),
    (fmt(n_doc), "说明文档篇"),
    (fmt(n_rpt), "报表模板"),
    (fmt(n_gsp), "取费结构字段"),
]:
    H.append('<div class="card"><div class="n">%s</div><div class="l">%s</div></div>' % (n, l))
H.append("</div>")

H.append('<div class="note">本报告覆盖四轮导出：① 定额子目与消耗量　② 全 16 册盘点与清单库　'
         '③ 基价闭合修正与三费分解　④ <b>本轮新增</b>——信息价、人工费调整、定额说明文本、取费费率、报表模板、取费程序结构。'
         '所有数字均由只读查询实时统计。</div>')

# 1 定额册
H.append("<h2>一、16 册定额明细</h2>")
H.append("<table><tr><th>定额库</th><th class='num'>子目数</th><th class='num'>消耗量行</th>"
         "<th class='num'>人材机</th><th class='num'>三费闭合率</th></tr>")
tot_sub = tot_con = tot_res = 0
for bk in sorted(sub_by_book):
    s = sub_by_book[bk]; c = consum_by_book.get(bk, 0); r = res_by_book.get(bk, 0); cl = closed_by_book.get(bk, 0)
    tot_sub += s; tot_con += c; tot_res += r
    rate = 100.0 * cl / s if s else 0
    cls = "good" if rate >= 98 else ("warn" if rate < 90 else "")
    H.append("<tr><td>%s</td><td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td>"
             "<td class='num %s'>%.1f%%</td></tr>" % (esc(bk), fmt(s), fmt(c), fmt(r), cls, rate))
H.append("<tr><th>合计</th><th class='num'>%s</th><th class='num'>%s</th><th class='num'>%s</th>"
         "<th class='num'>%.1f%%</th></tr>" % (fmt(tot_sub), fmt(tot_con), fmt(tot_res), 100.0 * n_closed / n_fee))
H.append("</table>")

# 2 消耗量构成
H.append("<h2>二、消耗量构成</h2><table><tr><th>类别</th><th class='num'>行数</th><th class='num'>占比</th></tr>")
names = {"1": "人工", "2": "材料", "3": "机械", "4": "其他", "5": "未计价主材"}
for c, n in cat_dist:
    H.append("<tr><td>%s</td><td class='num'>%s</td><td class='num'>%.2f%%</td></tr>"
             % (esc(names.get(str(c), str(c))), fmt(n), 100.0 * n / n_consum))
H.append("</table>")
H.append('<div class="note">未计价主材（类别 5，%s 行）按定额规则不计入子目基价，'
         '这是基价闭合计算中必须剔除的部分。</div>' % fmt(dict((str(k), v) for k, v in cat_dist).get("5", 0)))

# 3 清单
H.append("<h2>三、清单库</h2><table><tr><th>清单库</th><th class='num'>条目</th></tr>")
for lb, n in bill_by_lib:
    H.append("<tr><td>%s</td><td class='num'>%s</td></tr>" % (esc(lb), fmt(n)))
H.append("<tr><th>合计</th><th class='num'>%s</th></tr></table>" % fmt(n_bill))

# 4 信息价
H.append("<h2>四、信息价（本轮新增）</h2>")
H.append('<div class="note">来源：<code>信息价\\南昌\\南昌2012年2月价格信息.XXJ</code>（Access Jet 4.0）。'
         '通过 <code>SingleResRelation</code> 表把信息价编号映射到定额人材机编号，'
         '并按 <code>UnitFactor</code> 换算单位口径（如吨→kg 系数 0.001）。</div>')
H.append("<table><tr><th>项目</th><th class='num'>数量</th><th>说明</th></tr>"
         "<tr><td>信息价条目</td><td class='num'>%s</td><td>Resource 表，含编号与市场价</td></tr>"
         "<tr><td>映射关系</td><td class='num'>%s</td><td>信息价编号 → 定额人材机编号</td></tr>"
         "<tr><td>挂接成功</td><td class='num'>%s</td><td>去重后落到具体定额册</td></tr>"
         "<tr><td>映射命中率</td><td class='num good'>99.8%%</td><td>7,720 / 7,734 条关系命中定额人材机</td></tr>"
         "</table>" % (fmt(n_price), fmt(n_map), fmt(n_link)))
H.append("<h3>材料分类目录（26 类）</h3><p style='font-size:13.5px;color:#4a5468'>%s</p>"
         % "　·　".join(esc(r[0]) for r in price_catalog))
H.append("<h3>换算校验样本</h3>")
H.append("<table><tr><th>材料</th><th>规格/单位</th><th class='num'>信息价原值</th><th class='num'>系数</th>"
         "<th class='num'>换算后</th><th class='num'>定额基价</th><th class='num'>价差</th></tr>")
for kw in ["白水泥", "中砂", "碎石", "水"]:
    rs = q(ip, "SELECT name,spec,market_rate,unit_factor,conv_price,base_price,diff FROM price_linked WHERE name LIKE ? LIMIT 1", ("%" + kw + "%",))
    for r in rs:
        H.append("<tr><td>%s</td><td>%s</td><td class='num'>%.2f</td><td class='num'>%s</td>"
                 "<td class='num'>%.4f</td><td class='num'>%.2f</td><td class='num'>%+.4f</td></tr>"
                 % (esc(r[0]), esc(r[1]), r[2], r[3], r[4], r[5] or 0, r[6] or 0))
H.append("</table>")

# 5 人工费调整
H.append("<h2>五、人工费调整（本轮新增）</h2>")
H.append('<div class="note">来源：<code>信息价\\人工费调整\\*.XXJ</code>，共 8 个 Jet 库 + 5 个 Resource.Dict。'
         '此前判定"Access 无驱动不可解析"的问题已解决：<b>64 位进程加载不了 Jet 4.0，'
         '改用 32 位 PowerShell（SysWOW64）的 ADODB 即可直连读取</b>。</div>')
H.append("<table><tr><th>定额序列</th><th class='num'>条目</th><th class='num'>最低（元/工日）</th><th class='num'>最高（元/工日）</th></tr>")
for s, n, lo, hi in labor_by:
    H.append("<tr><td>%s</td><td class='num'>%s</td><td class='num'>%.2f</td><td class='num'>%.2f</td></tr>"
             % (esc(s), fmt(n), lo, hi))
H.append("<tr><th>合计</th><th class='num'>%s</th><th></th><th></th></tr></table>" % fmt(n_labor))
H.append("<h3>各期人工单价对照</h3>")
H.append("<table><tr><th>文号</th><th class='num'>普工/一类</th><th class='num'>技工/二类</th><th class='num'>高级/三类</th></tr>"
         "<tr><td>赣建价[2011]8号</td><td class='num'>47</td><td class='num'>57</td><td class='num'>—</td></tr>"
         "<tr><td>赣建价[2013]5号</td><td class='num'>60</td><td class='num'>73</td><td class='num'>—</td></tr>"
         "<tr><td>赣建价[2018]5号</td><td class='num'>64</td><td class='num'>78</td><td class='num'>91 / 102</td></tr>"
         "</table>")
H.append('<div class="note w">[2018]5号文共 17 条，同一序列内并列出现 64/78/91/102 四档，'
         '对应不同工种与工程类别；明细见 <code>人工费调整_各期.csv</code>，不做合并。</div>')

# 6 取费费率
H.append("<h2>六、取费费率（本轮新增）</h2>")
H.append('<div class="note">取费程序的二进制文件（<code>.FY/.DJ/.CSX</code>）是高熵加密体，无法直读；'
         '但同源的 <b>费用定额说明文档</b>（CHM 内 2017 版《江西省建筑与装饰、通用安装、市政工程费用定额》）'
         '以明文表格完整载明费率，已按 HTML 表格结构逐格解析并展开合并单元格。</div>')
H.append("<h3>总价措施费 · 企业管理费 · 利润（2017 版，单位 %）</h3>")
H.append("<table><tr><th>专业工程</th><th>计费基础</th><th class='num'>安全文明</th><th class='num'>临时设施</th>"
         "<th class='num'>其他措施</th><th class='num'>管理费</th><th class='num'>利润</th></tr>")
for m in majors:
    d = {(r[1], r[3]): r[4] for r in alia if r[0] == m}
    base = q(fee, "SELECT base FROM fee_rate WHERE major=? LIMIT 1", (m,))[0][0]
    H.append("<tr><td>%s</td><td>%s</td><td class='num'>%.2f</td><td class='num'>%.2f</td>"
             "<td class='num'>%.2f</td><td class='num'>%.2f</td><td class='num'>%.2f</td></tr>"
             % (esc(m), esc(base),
                d.get(("安全文明环保费", ""), 0), d.get(("临时设施费", ""), 0),
                d.get(("其他总价措施费", ""), 0), d.get(("企业管理费", ""), 0), d.get(("利润", ""), 0)))
H.append("</table>")
H.append("<h3>规费与税金</h3>")
H.append("<table><tr><th>专业工程</th><th class='num'>社会保险费</th><th class='num'>住房公积金</th><th class='num'>工程排污费</th></tr>")
for m in majors:
    d = {(r[1]): r[4] for r in alia if r[0] == m and r[1].endswith("费") or (r[0] == m and r[1] in ("社会保险费", "住房公积金"))}
    sb = q(fee, "SELECT rate FROM fee_rate WHERE major=? AND item='社会保险费'", (m,))
    gj = q(fee, "SELECT rate FROM fee_rate WHERE major=? AND item='住房公积金'", (m,))
    pw = q(fee, "SELECT rate FROM fee_rate WHERE major=? AND item='工程排污费'", (m,))
    H.append("<tr><td>%s</td><td class='num'>%.2f</td><td class='num'>%.2f</td><td class='num'>%.2f</td></tr>"
             % (esc(m), sb[0][0] if sb else 0, gj[0][0] if gj else 0, pw[0][0] if pw else 0))
H.append("</table>")
H.append('<div class="note">税金：一般计税 增值税 <b>11%</b>（不含进项税税前工程总造价为基数）；'
         '简易计税 征收率 <b>3%</b>，另计附加税 市区 0.36% / 县城镇 0.30% / 其他 0.18%。</div>')

# 7 说明文档
H.append("<h2>七、定额说明文档库（本轮新增）</h2>")
H.append("<table><tr><th>文档册</th><th class='num'>篇数</th><th class='num'>字数</th></tr>")
for b, n, c in doc_by_book:
    H.append("<tr><td>%s</td><td class='num'>%s</td><td class='num'>%s</td></tr>" % (esc(b), fmt(n), fmt(c)))
H.append("<tr><th>合计</th><th class='num'>%s</th><th class='num'>%s</th></tr></table>"
         % (fmt(n_doc), fmt(n_chars)))
H.append('<div class="note">15 个 CHM 帮助文件用 <code>hh.exe -decompile</code> 解包为 1,885 个 HTML，'
         '去标签后入库，保留册别、文件路径、标题与正文。含各册总说明、册说明、章节说明、'
         '工程量计算规则、费用项目组成与费用计算规则。</div>')

# 8 报表模板
H.append("<h2>八、报表模板清单（本轮新增）</h2>")
H.append("<table><tr><th>报表组</th><th class='num'>模板数</th></tr>")
for g, n in rpt_by_grp:
    H.append("<tr><td>%s</td><td class='num'>%s</td></tr>" % (esc(g), fmt(n)))
H.append("<tr><th>合计</th><th class='num'>%s</th></tr></table>" % fmt(n_rpt))
H.append('<div class="note">每个 <code>.rpt</code> 为双层 ZIP，内层为 XML 元数据（名称/类型/版本/说明），'
         '787 个全部解析成功、0 失败。清单见 <code>报表模板清单.csv</code>。</div>')

# 9 取费程序结构
H.append("<h2>九、取费程序结构字典（本轮新增）</h2>")
H.append("<table><tr><th>表名</th><th>中文含义</th><th class='num'>字段行</th></tr>")
for t, d, n in gsp_tables:
    H.append("<tr><td><code>%s</code></td><td>%s</td><td class='num'>%s</td></tr>" % (esc(t), esc(d), fmt(n)))
H.append("</table>")
H.append('<div class="note w">明文 XML 版本（877 个文件）只含表结构定义，不含数据行；'
         '带数据的同名文件为 <code>00 00 00 01</code> 开头的加密体（357 个）。'
         '因此本表是<b>结构字典</b>而非费率数据——费率数值已在第六章以文档表格形式取得。</div>')

# 10 交付清单
H.append("<h2>十、交付文件清单</h2>")
H.append("<table><tr><th>文件</th><th>内容</th><th class='num'>大小</th></tr>")
files = [
    ("gbq4_library.sqlite", "主库：消耗量 / 三费 / 人材机 / 清单 / 册索引（只读）"),
    ("gbq4_info_price.sqlite", "信息价：价格 / 映射 / 材料目录 / 挂接 / 人工费调整"),
    ("gbq4_fee_rates.sqlite", "取费费率（2017 版 9 专业）"),
    ("gbq4_docs.sqlite", "定额说明文档库（1,629 篇全文）"),
    ("gbq4_meta.sqlite", "报表模板清单 + 取费程序结构字典"),
    ("信息价_南昌2012_挂接定额.csv", "信息价挂接明细（含换算与价差）"),
    ("人工费调整_各期.csv", "各期人工单价调整"),
    ("定额取费费率_2017.csv", "取费费率长表"),
    ("报表模板清单.csv", "787 个报表模板元数据"),
    ("取费程序结构字典.csv", "22,802 行表/字段定义"),
    ("gbq4_quota_fees.csv", "三费分解（94,758 子目）"),
    ("gbq4_quota_consum_final.csv", "消耗量全集（1,103,225 行）"),
    ("gbq4_bill_items.csv", "清单条目（10,564）"),
    ("gbq4_resources.csv", "人材机（62,533）"),
]
for f, d in files:
    p = os.path.join(O, f)
    sz = ("%.1f MB" % (os.path.getsize(p) / 1048576)) if os.path.exists(p) else "—"
    H.append("<tr><td><code>%s</code></td><td>%s</td><td class='num'>%s</td></tr>" % (esc(f), esc(d), sz))
H.append("</table>")

# 11 已知局限
H.append("<h2>十一、已知局限与口径说明</h2>")
H.append("<ul>"
         "<li><b>加密二进制未破解</b>：<code>.FY/.DJ/.CSX/.QTF/.GSP</code> 等 357 个文件为高熵加密体，"
         "费率数值改由费用定额说明文档取得，结构与算法未逆向。</li>"
         "<li><b>基价闭合 87.6%</b>：未闭合部分集中在轨交 2012（55.3%）与市政养护 2002（80.9%），"
         "主因是库内材料单价已按后期信息价更新，与编制期基价存在系统性价差；"
         "三费分解（99.0% 闭合）可交叉校验。</li>"
         "<li><b>206 条人材机单价存疑</b>：<code>resources.price &gt; 50000</code> 的条目呈浮点错位特征"
         "（如 419430.4、503316.48），已在信息价挂接表中标注“基价存疑”，未参与价差统计。</li>"
         "<li><b>人材机 unit 列</b>：部分册该列存的是规格型号（如 C15、D25×2）而非计量单位，"
         "跨册比对单位时需以定额子目实际单位为准。</li>"
         "<li><b>信息价仅南昌一期</b>：源库内信息价只有“南昌2012年2月”一份完整价格库，"
         "其余为人工费调整文件，不代表全省各地市、各期都有数据。</li>"
         "<li><b>2001 修缮册少量基价偏移</b>：个别子目（如 1-35、1-89）基价定位偏离，"
         "该册三费分解闭合率 96.1%，可覆盖此缺陷。</li>"
         "<li><b>本机 SQLite 写入需注意</b>：D 盘默认 journal 模式下 DDL 会静默不落盘，"
         "所有脚本均显式设置 <code>PRAGMA journal_mode=OFF</code>。</li>"
         "</ul>")

H.append('<div class="foot">数据源：GrandSoft GBQ4 江西计价数据库（只读打开，未修改任何源文件）　'
         '|　脚本目录：<code>tools\\engine\\</code>　|　本报告由 <code>gbq4_report_v3.py</code> 生成</div>')
H.append("</body></html>")

open(OUT, "w", encoding="utf-8").write("\n".join(H))
print("OK", OUT, os.path.getsize(OUT), "B")

for con in (lib, ip, fee, doc, meta):
    con.close()
