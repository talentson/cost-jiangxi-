# -*- coding: utf-8 -*-
"""参考库质量体检：报告生成且关键计数自洽。"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "reference" / "参考库质量.md"


def test_ref_quality_report():
    if not (ROOT / "out" / "sjms_quota.sqlite").is_file():
        import pytest
        pytest.skip("缺参考库")
    r = subprocess.run([sys.executable, "-B", "-X", "utf8",
                        str(ROOT / "tools" / "engine" / "ref_quality.py")],
                       capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))
    assert r.returncode == 0, r.stderr
    text = OUT.read_text(encoding="utf-8")
    m = re.search(r"配对总数 \*\*(\d+)\*\*，覆盖清单 \*\*(\d+)\*\*", text)
    assert m, text[:200]
    pairs, codes = int(m.group(1)), int(m.group(2))
    assert pairs >= codes > 0
    assert "## 五、多套法分布" in text
