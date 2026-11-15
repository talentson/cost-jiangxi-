# -*- coding: utf-8 -*-
import sqlite3
con = sqlite3.connect(r"D:\dsh\计价软件\out\gld_derived.sqlite")
c = con.cursor()
print("== 合盛路 real_measure")
for r in c.execute("SELECT seq,code,name,base,rate,amount FROM real_measure WHERE road='合盛路'"):
    print("  ", r)
print("== 合盛路 real_fee_tax")
for r in c.execute("SELECT seq,name,base_text,base_value,rate,amount FROM real_fee_tax WHERE road='合盛路'"):
    print("  ", r)
con.close()
