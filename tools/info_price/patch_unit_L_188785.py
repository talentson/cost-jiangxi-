# -*- coding: utf-8 -*-
"""补丁：188785 / 188786 单位 T → L（2021-05 p96 原图为 L，价格 45 正确）。

回图证据：out\信息价\_gate\_ucheck85\extreme\188785_2021-05_p96_full.png
  - 序 105 外墙高级真石漆 NH-6001A 硅树脂罩光清漆 罩面层 | 单位 L | 45
  - 序 106 外墙水包砂 NH-1009A 臻质感专用底漆 底漆层 | 单位 L | 45
库内 unit='T' / unit_norm='t' / price_norm=0.045 系错读（L 与 T 形近）。

只改单位相关字段，不动 price；price_norm 按本库 L 口径重算（价 × 1000，与同期 L 行一致）。
用法：python patch_unit_L_188785.py [--apply]   默认 dry-run
"""
import sqlite3, sys, shutil, datetime, os

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
IDS = (188785, 188786)
apply = "--apply" in sys.argv

con = sqlite3.connect(DB)
c = con.cursor()
c.execute("select id,unit,unit_norm,price,price_norm,usable,unit_src,unit_fix from info_price where id in (?,?)", IDS)
before = c.fetchall()
print("BEFORE:")
for r in before:
    print("  ", r)

if apply:
    bak = DB + ".bak_unitL_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    shutil.copy2(DB, bak)
    print("backup:", bak, os.path.getsize(bak), "bytes")
    for rid, unit, unorm, price, pnorm, usable, usrc, ufix in before:
        new_pnorm = round(price * 1000.0, 4)
        c.execute("""update info_price set unit='L', unit_norm='l', price_norm=?,
                     unit_src='回图校正', unit_fix='1' where id=?""", (new_pnorm, rid))
        print(f"  updated id={rid}: unit T→L, price_norm {pnorm} → {new_pnorm}")
    con.commit()

c.execute("select id,unit,unit_norm,price,price_norm,usable,unit_src,unit_fix from info_price where id in (?,?)", IDS)
print("AFTER:")
for r in c.fetchall():
    print("  ", r)

# 全库不受影响的核对
c.execute("select count(*) from info_price where usable=0")
print("\n不可用合计 =", c.fetchone()[0], "(应保持 10,903)")
c.execute("select count(*) from info_price where usable=1")
print("可用合计   =", c.fetchone()[0], "(应保持 260,602)")
con.close()
print("\n模式:", "APPLIED" if apply else "DRY-RUN（加 --apply 落库）")
