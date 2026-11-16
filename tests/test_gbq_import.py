# -*- coding: utf-8 -*-
"""GBQ4 .xls → 表-08 → project.db 的测试（先红后绿）。
   ① read_bill_rows(rows) 纯函数：吃行列表，两路共用
   ② read_bill_table(ws) 保持可用（向后兼容）
   ③ CLI `import-boq-xlsx --fmt gbq-xls --file <真实件>` 能落 project.db，status 出工程树
"""
import os, sqlite3, subprocess, sys
import pytest

B = r'D:\dsh\计价软件'
PY = sys.executable
sys.path.insert(0, B)
XLS19 = os.path.join(B, r'out\gbq4_export\19#楼室外钢梯\19#楼室外钢梯\19#楼室外钢梯.xls')


def test_read_bill_rows_pure():
    """纯函数：给行列表就能出 Section/BillItem，不需要 worksheet。"""
    from tools.import_.gccp_xlsx import read_bill_rows
    rows = [
        ("表-08 分部分项工程和单价措施项目清单与计价表",),
        ("项目编码", "项目名称", "项目特征描述", "计量单位", "工程量", "综合单价", "综合合价"),
        ("", "A 土石方工程", "", "", "", "", ""),
        ("040101001001", "机械平整场地", "1.土壤类别:三类土", "m2", 2585.65, 1.5, 3878.475),
        ("010606001001", "钢梯", "1.材质:Q235", "t", 2.13, 8000, 17040),
    ]
    sections = read_bill_rows(rows)
    codes = [b.code for s in sections for b in s.bills]
    assert codes == ["040101001001", "010606001001"], codes
    assert str(sections[0].bills[0].qty) == "2585.65"


def test_read_bill_table_ws_still_works():
    """向后兼容：worksheet 入口还在。"""
    import openpyxl
    from tools.import_.gccp_xlsx import read_bill_table
    assert callable(read_bill_table)


def test_cli_gbq_xls_import(tmp_path):
    """CLI 走 gbq-xls 分支：落 project.db，清单行数与源表一致。"""
    d = str(tmp_path / 'proj')
    r0 = subprocess.run([PY, os.path.join(B, 'tools', 'cli.py'), 'init', '--dir', d],
                        cwd=B, capture_output=True, text=True, encoding='utf-8', errors='ignore')
    assert r0.returncode == 0, r0.stdout + r0.stderr
    r = subprocess.run([PY, os.path.join(B, 'tools', 'cli.py'), 'import-boq-xlsx',
                        '--dir', d, '--fmt', 'gbq-xls', '--file', XLS19],
                       cwd=B, capture_output=True, text=True, encoding='utf-8', errors='ignore')
    assert r.returncode == 0, 'CLI 失败：\n' + r.stdout + r.stderr
    assert 'IMPORT_RESULT=PASS' in r.stdout, r.stdout
    con = sqlite3.connect(os.path.join(d, 'project.db'))
    n = con.execute('select count(*) from boq_item').fetchone()[0]
    names = [x for (x,) in con.execute('select name from boq_item order by id')]
    con.close()
    assert n >= 4, '清单行数 %d 过少：%s' % (n, names)
    assert any('钢梯' in str(x) for x in names), names
    s = subprocess.run([PY, os.path.join(B, 'tools', 'cli.py'), 'status', '--dir', d],
                       cwd=B, capture_output=True, text=True, encoding='utf-8', errors='ignore')
    assert s.returncode == 0, s.stdout + s.stderr
    assert str(n) in s.stdout, s.stdout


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
