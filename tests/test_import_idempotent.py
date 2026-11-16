# -*- coding: utf-8 -*-
"""同一目录重复 import-csv：换算数必须仍是 6（不能累加成 12）。"""
import os, sqlite3, subprocess, sys
import pytest

B = r'D:\dsh\计价软件'
PY = sys.executable
CLI = os.path.join(B, 'tools', 'cli.py')
CSV = os.path.join(B, 'tools', 'cli_sample', '清单与组价样例.csv')


def _run(*args):
    return subprocess.run([PY, CLI] + list(args), cwd=B, capture_output=True,
                          text=True, encoding='utf-8', errors='ignore')


def test_reimport_same_dir_keeps_counts(tmp_path):
    d = str(tmp_path / 'p')
    assert _run('init', '--dir', d).returncode == 0
    for i in (1, 2, 3):
        r = _run('import-csv', '--dir', d, '--csv', CSV)
        assert r.returncode == 0, r.stdout + r.stderr
        con = sqlite3.connect(os.path.join(d, 'project.db'))
        n_item = con.execute('select count(*) from boq_item').fetchone()[0]
        n_sub = con.execute('select count(*) from boq_subitem').fetchone()[0]
        n_cv = con.execute('select count(*) from conversion_instance').fetchone()[0]
        con.close()
        assert (n_item, n_sub, n_cv) == (10, 11, 6), '第 %d 次导入后 %s' % (i, (n_item, n_sub, n_cv))
