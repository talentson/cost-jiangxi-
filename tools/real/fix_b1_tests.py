# -*- coding: utf-8 -*-
"""① 测试补 B1 语义（缺 → total=None；给值 → 恒等式）；② sjms 闭环脚本处理缺源态。"""
p = r'tests\test_fee_no_fabricated.py'
s = open(p, encoding='utf-8-sig').read()
old = '''def test_summarize_identity_and_no_constants():
    import calc_boq_poc as engine
    r = engine.summarize('2013', D('1000'), D('300'), D('0'), D('100'),
                         O=D('0'), B=D('0'), other=[])
    rows = [(c, n, D(v)) for c, n, v in r['rows']]'''
new = '''def test_summarize_identity_and_no_constants():
    import calc_boq_poc as engine
    # B1（单价措施人工）必须显式给：缺失时 C/I/K/M 一律 None，不出数
    r = engine.summarize('2013', D('1000'), D('300'), D('0'), D('100'),
                         O=D('0'), B=D('0'), other=[], B1=D('80'))
    rows = [(c, n, D(v)) for c, n, v in r['rows'] if v is not None]'''
assert old in s
s = s.replace(old, new, 1)
s = s.replace('''    assert '缺源' in r and r['缺源'], '无源必须标缺源' ''',
'''    assert '缺源' in r and r['缺源'], '无源必须标缺源' ''')
s += '''

def test_summarize_b1_missing_yields_no_total():
    """B1 缺 → C/I/K/M 全 None、total None（不许把 B1 当 0 低估）。"""
    import calc_boq_poc as engine
    r = engine.summarize('2013', D('1000'), D('300'), D('0'), D('100'),
                         O=D('0'), B=D('0'), other=[], B1=None)
    assert r['total'] is None
    assert r['C'] is None and r['I'] is None and r['K'] is None
    assert any('B1' in x for x in r['缺源']), r['缺源']


def test_sources_rejects_numeric_values():
    """sources 只许装语义值；塞数值必须 raise（第八个编造点）。"""
    import calc_boq_poc as engine
    import pytest
    with pytest.raises(ValueError):
        engine.summarize('2013', D('1000'), D('300'), D('0'), D('100'),
                         O=D('0'), B=D('0'), other=[], B1=D('80'),
                         sources={'单价措施人工额': '0'})
'''
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('测试已补 B1 语义与值域用例')

q = r'tools\real\verify_sjms_loop.py'
t = open(q, encoding='utf-8-sig').read()
t = t.replace('''rows = [D(x[2]) for x in p['rows'] if '总造价' not in str(x[1])]''',
              '''rows = [D(x[2]) for x in p['rows'] if '总造价' not in str(x[1]) and x[2] is not None]''')
t = t.replace('''print('Σ rows = %s ｜ 恒等式 Σrows==total : %s ｜ Σ(单价×量)==清单合价 : %s'
      % (money(sum(rows, D(0))),
         'PASS' if money(sum(rows, D(0))) == D(str(r[0]['total'])) else 'FAIL',
         'PASS' if bad == 0 else 'FAIL'))''',
'''_tot = r[0]['total']
print('Σ rows(仅非空行) = %s ｜ fee_result.total = %s ｜ Σ(单价×量)==清单合价 : %s'
      % (money(sum(rows, D(0))), _tot, 'PASS' if bad == 0 else 'FAIL'))
print('恒等式 Σrows==total : %s'
      % ('N/A（缺源不出数）' if _tot is None
         else ('PASS' if money(sum(rows, D(0))) == D(str(_tot)) else 'FAIL')))''')
open(q, 'w', encoding='utf-8', newline='\n').write(t)
import ast; ast.parse(t); print('sjms 闭环脚本已处理缺源态')
