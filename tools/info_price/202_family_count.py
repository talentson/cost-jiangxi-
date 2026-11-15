# -*- coding: utf-8 -*-
"""数族表：族数、可匹配族数、别名条数，供规格文档引用。"""
import os, sys
WS = r'D:\dsh\计价软件'
sys.path.insert(0, os.path.join(WS, 'tools', 'info_price'))
import thesaurus as T

fam = T.FAMILIES
print('族数 %d' % len(fam))
print('可匹配(matchable=True) %d' % sum(1 for f in fam if f['matchable']))
print('不可匹配 %d：%s' % (sum(1 for f in fam if not f['matchable']),
                        '、'.join(f['family'] for f in fam if not f['matchable'])))
print('别名条数 %d；去重后 %d' % (sum(len(f['aliases']) for f in fam), len(T.ALIAS_INDEX)))
print('一票制组 %d；多品目族 %d' % (len(T.STRICT_GROUPS), len(T.SAME_ITEM_FAMILIES)))
print('族名：' + '、'.join(f['family'] for f in fam))
