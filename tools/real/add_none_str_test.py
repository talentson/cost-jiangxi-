# -*- coding: utf-8 -*-
"""把「None 不许经 str()」固化成用例：compute_fee 返回值里不得出现字符串 'None'。"""
p = r'tests\test_fee_no_fabricated.py'
s = open(p, encoding='utf-8-sig').read()
if 'test_compute_fee_never_returns_none_string' not in s:
    s += '''

def test_compute_fee_never_returns_none_string(tmp_path):
    """返回值里的 None 不许经过 str()：否则下游每个调用方都得自己防 'None'。

    现场：cli.py:563 曾写 `"O": str(res.get("O"))`，缺源时得到字符串 'None'，
    界面判据把它判红（2026-11-16）。同类已出现三次（引擎 total、文书 payload_of、界面 B）。
    """
    import importlib.util
    cli_path = os.path.join(B, "tools", "cli.py")
    spec = importlib.util.spec_from_file_location("cli_mod", cli_path)
    m = importlib.util.module_from_spec(spec)
    sys.argv = ["cli"]
    spec.loader.exec_module(m)
    d = str(tmp_path / "p")
    subprocess.run([PY, cli_path, "init", "--dir", d], cwd=B, capture_output=True)
    subprocess.run([PY, cli_path, "import-csv", "--dir", d, "--csv",
                    os.path.join(B, "tools", "cli_sample", "清单与组价样例.csv")],
                   cwd=B, capture_output=True)
    r = m.compute_fee(m._db(d), "2013")
    bad = [k for k, v in r.items() if isinstance(v, str) and v.strip().lower() == "none"]
    assert not bad, "返回值里出现字符串 None：%s" % bad
    assert r["total"] is None, "无汇总行时 total 必须是 None 而不是数字"
'''
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('用例已加：compute_fee 不返回字符串 None')
