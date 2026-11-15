# -*- coding: utf-8 -*-
"""thesaurus 闸门自测（12 条断言）。退出码 0=PASS / 1=FAIL。"""
import os, sys
WS = r'D:\dsh\计价软件'
sys.path.insert(0, os.path.join(WS, 'tools', 'info_price'))
import thesaurus as T

cases = []


def chk(desc, cond):
    cases.append((desc, bool(cond)))


# 1 归一化
chk('Φ12 → D12', 'D12' in T.normalize('Φ12'))
chk('mm² → mm2', T.normalize('mm²') == 'mm2')
chk('全角括号 → 半角', T.normalize('（综合）') == '(综合)')

# 2 族归属
chk('螺纹钢→钢筋', T.classify('螺纹钢 HRB400 Φ12')['family'] == '钢筋')
chk('商品砼→混凝土', T.classify('商品砼 C30')['family'] == '混凝土')
chk('水泥砂浆→现场拌砂浆(不可匹配)', T.classify('水泥砂浆1:2.5')['matchable'] is False)
chk('汽车式起重机→机械台班(不可匹配)', T.classify('汽车式起重机 25t')['matchable'] is False)

# 3 单位
chk('t↔kg 相容', T.units_compatible('t', 'kg'))
chk('m3↔t 不相容', not T.units_compatible('m3', 't'))
chk('t→kg 换算 ×1000', T.convert_price(1.0, 't', 'kg') == 1000.0)

# 4 互斥与品目同一
chk('水≠柴油', not T.item_compatible('水', '柴油', '能源')[0])
chk('脚手架管≠镀锌钢管', T.exclusive_conflict('镀锌钢管', '钢管（脚手架用）') != '')
chk('改性沥青≠普通沥青', T.exclusive_conflict('改性石油沥青', '石油沥青（国产）') != '')
chk('C30≠C25', T.spec_compatible('商品砼 C30', '', '非泵送砼', 'C25')[0] is False)
chk('C30=C30', T.spec_compatible('商品砼 C30', '', '非泵送砼', 'C30')[0] is True)
chk('粗粒式沥青混凝土↔粗粒式沥青砼', T.item_compatible('粗粒式沥青混凝土', '粗粒式沥青砼', '沥青混凝土')[0])

bad = [c for c in cases if not c[1]]
for d, ok in cases:
    print('%s  %s' % ('PASS' if ok else 'FAIL', d))
print('\nTHESAURUS_SELFTEST=%s (%d/%d)' % ('PASS' if not bad else 'FAIL', len(cases) - len(bad), len(cases)))
sys.exit(0 if not bad else 1)
