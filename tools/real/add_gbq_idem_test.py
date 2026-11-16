# -*- coding: utf-8 -*-
"""GBQ .xls 路径同样要幂等：同一文件重复导入，清单数不翻倍。"""
p = r'tests\test_gbq_import.py'
s = open(p, encoding='utf-8-sig').read()
if 'test_reimport_gbq_xls_idempotent' not in s:
    s += '''

def test_reimport_gbq_xls_idempotent(tmp_path):
    """同一 .xls 重复导入：清单数必须仍为 5（原来 `insert or replace` 无唯一键会翻倍）。"""
    d = str(tmp_path / 'proj')
    cli = os.path.join(B, 'tools', 'cli.py')
    subprocess.run([PY, cli, 'init', '--dir', d], cwd=B, capture_output=True)
    for i in (1, 2):
        r = subprocess.run([PY, cli, 'import-boq-xlsx', '--dir', d, '--fmt', 'gbq-xls',
                            '--file', XLS19], cwd=B, capture_output=True,
                           text=True, encoding='utf-8', errors='ignore')
        assert r.returncode == 0, r.stdout + r.stderr
        con = sqlite3.connect(os.path.join(d, 'project.db'))
        n = con.execute('select count(*) from boq_item').fetchone()[0]
        con.close()
        assert n == 5, '第 %d 次导入后清单数 %d' % (i, n)
'''
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('GBQ 幂等用例已加')
