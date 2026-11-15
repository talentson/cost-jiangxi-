# -*- coding: utf-8 -*-
import csv, os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
G=r"D:\dsh\计价软件\out\信息价\_gate"; DB=r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con=sqlite3.connect("file:"+DB.replace("\\","/")+"?mode=ro",uri=True)
rows=[r for r in csv.DictReader(open(os.path.join(G,"覆盖率v3_逐行分解.csv"),encoding="utf-8-sig"))
      if r["hit_scope"]=="PROV" and str(r["keeps_R3"])=="1"]
for key in ("脱模剂","底漆","半硬塑料管"):
    sel=[r for r in rows if r["name"].strip()==key]
    print("\n== 池材料 %s ：%d 行"%(key,len(sel)))
    for r in sel[:3]:
        iid=(r["info_id"] or "").strip()
        print("  分解件 info_id=%r info_name=%r info_price=%r unit=%r"%(iid,r["info_name"],r["info_price"],r["unit"]))
        if iid.isdigit():
            q=con.execute("select id,name,ifnull(spec,''),ifnull(unit,''),price,city,level from info_price where id=?",(int(iid),)).fetchone()
            print("     库内该 id ->",q)
    # 库里该名全部行
    q=con.execute("select id,name,ifnull(spec,''),ifnull(unit,''),price,city from info_price where issue='2021-06' and name=? and ifnull(usable,1)=1 and price>0",(sel[0]["info_name"].strip() if sel else "",)).fetchall()
    print("     库内该 info_name 行数 %d："%len(q), q[:6])
