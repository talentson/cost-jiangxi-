# -*- coding: utf-8 -*-
"""2024 清单库「明文优先」取证：逐文件熵 + GBK 关键词命中 + 结构头。

判据：
  - 若明文里出现「计量单位」「计算规则」「按设计图示」等，则说明单位/规则可从明文取；
  - 若只有「项目特征/工作内容」类文本（内容指引），则 2024 只能保留编码+名称。
"""
import os, re, math, collections

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\清单库\工程量清单项目计量标准(2024-江西)"
KW = ['计量单位', '计算规则', '工程量计算', '按设计图示', '项目特征', '工作内容', '单位', 'm3', 'm2']


def entropy(b):
    if not b:
        return 0.0
    c = collections.Counter(b)
    n = len(b)
    return -sum((v / n) * math.log2(v / n) for v in c.values())


def gbk_hits(b, kw):
    # 逐编码尝试（GBK 双字节）
    hits = 0
    raw = kw.encode('gbk', 'ignore')
    i = 0
    while True:
        j = b.find(raw, i)
        if j < 0:
            break
        hits += 1
        i = j + 1
    return hits


for root, dirs, files in os.walk(BASE):
    for f in sorted(files):
        p = os.path.join(root, f)
        raw = open(p, 'rb').read()
        rel = os.path.relpath(p, BASE)
        h = entropy(raw[:65536])
        hits = {k: gbk_hits(raw, k) for k in KW}
        txtlike = sum(hits.values())
        print('%-32s %9d 熵%.2f  命中%s' % (rel[:32], len(raw), h,
                                       {k: v for k, v in hits.items() if v} or '无'))
        if txtlike:
            # 打印首个命中上下文
            for k in ('计量单位', '计算规则', '按设计图示'):
                if hits[k]:
                    rawk = k.encode('gbk')
                    j = raw.find(rawk)
                    ctx = raw[max(0, j - 60):j + 90]
                    print('   [%s] @%d: %r' % (k, j, ctx))
                    break
