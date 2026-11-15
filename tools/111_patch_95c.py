# -*- coding: utf-8 -*-
"""修 95：zero_price_rows.csv 改为按最终状态导出（避免二次运行写成空表）。"""
import io

p = r"D:\dsh\计价软件\tools\95_zero_price_fix.py"
s = io.open(p, encoding='utf-8').read()
old = """with open(os.path.join(OUT, 'zero_price_rows.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.DictWriter(f, fieldnames=['族名', '成员编码', '成员名称', '序列', '价格来源', '原状态'])
    w.writeheader()
    w.writerows(zero)"""
new = """zero_final = [{'族名': r['族名'], '成员编码': r['成员编码'], '成员名称': r['成员名称'],
               '序列': r['序列'], '价格来源': r['价格来源'],
               '原状态': (r['价格口径'] if r.get('价格口径') == '零价·不计' else '零价/空价')}
              for r in rows if r['价格状态'] == '待询价(零价源)']
with open(os.path.join(OUT, 'zero_price_rows.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.DictWriter(f, fieldnames=['族名', '成员编码', '成员名称', '序列', '价格来源', '原状态'])
    w.writeheader()
    w.writerows(zero_final)
print('zero_price_rows.csv: %d 行' % len(zero_final))"""
assert old in s
s = s.replace(old, new)
io.open(p, 'w', encoding='utf-8').write(s)
print('patched')
