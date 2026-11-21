# -*- coding: utf-8 -*-
r"""D2/D3 的 CLI 端复核（未映射专业 / 别名专业）。

用法：python tools\real\check_unmapped_profession_cli.py

两件事：
  D2 未映射专业（明挖工程）：rc=1、无 Python 栈、不出件、原因说「尚无定额库映射」
  D3 别名专业（园林工程）：修前被当成「无映射」拒掉；修后应正常组价 rc=0
      —— 别名只许有一处真相（fee_registry.BASE_ALIAS），库映射与程序选文件共用它。
另打印 CLI 失败尾巴原文：尾巴是否按病因分类是出件层的活（界面），这里只取证不判定。
"""
import json
import subprocess
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

WS = r"D:\dsh\计价软件"
sys.path.insert(0, WS)
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit  # noqa: E402
from tools.pricing_cli import project_to_dict                               # noqa: E402


def _json(tmp: Path) -> Path:
    bill = BillItem(code="040101001001", name="挖一般土方", feature="", unit="m3",
                    qty=Decimal("10"), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no="A1-130", name="", unit="", qty=Decimal("10"),
                                 price=Decimal("0"), amount=Decimal("0")))
    proj = Project(name="未映射专业复核",
                   units=[Unit(name="单位工程",
                               sections=[Section(name="土石方", bills=[bill])])])
    proj.system_id = "jx-2008-2004"
    src = tmp / "proj.json"
    src.write_text(json.dumps(project_to_dict(proj), ensure_ascii=False), encoding="utf-8")
    return src


def _run(src: Path, profession: str, out: Path):
    return subprocess.run(
        [sys.executable, str(Path(WS) / "tools" / "pricing_cli.py"), "price",
         str(src), "--system", "jx-2008-2004", "--profession", profession, "--out", str(out)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="d2d3_"))
    src = _json(tmp)

    p = _run(src, "明挖工程", tmp / "a.xlsx")
    tb = "Traceback (most recent call last)" in p.stderr
    named = "明挖工程" in p.stderr and "尚无定额库映射" in p.stderr
    print("== 明挖工程（真·无映射）")
    print("   RC=%d ｜ Traceback=%s ｜ 说明确归因=%s ｜ 出件=%s"
          % (p.returncode, tb, named, (tmp / "a.xlsx").exists()))
    print("   stderr 尾巴：%s" % [ln for ln in p.stderr.strip().splitlines()][-1:])
    d2 = p.returncode == 1 and not tb and named and not (tmp / "a.xlsx").exists()

    q = _run(src, "园林工程", tmp / "b.xlsx")
    print("== 园林工程（别名：程序侧认、库映射修前不认）")
    print("   RC=%d ｜ 出件=%s" % (q.returncode, (tmp / "b.xlsx").exists()))
    if q.returncode != 0:
        print("   stderr：%s" % q.stderr.strip().splitlines()[-2:])
    d3 = q.returncode == 0

    print("-" * 60)
    print("D2_CLI=%s" % ("PASS" if d2 else "FAIL"))
    print("D3_ALIAS_CLI=%s" % ("PASS" if d3 else "FAIL"))
    return 0 if (d2 and d3) else 1


if __name__ == "__main__":
    sys.exit(main())
