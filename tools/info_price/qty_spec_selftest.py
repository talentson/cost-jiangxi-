# -*- coding: utf-8 -*-
"""QTY_SPEC 用量形态识别回归用例（Chief：记在待办里不算修）。
   必须认得（判 COLUMN_SHIFT）：0.2kg/m²、m3、kg、立方米、t、m2、㎡、0.5 kg/㎡
   必须不认（是真规格）：AC-20C、SMA-13、P.O 42.5、HPB300φ10、350×150、Φ32、50*25、AC---13
"""
import sys, re
sys.stdout.reconfigure(encoding="utf-8")
UW={"m3","m2","kg","t","m","个","套","块","根","台","组","副","片","条","支","对","座","樘","件","工日","元"}
QTY=re.compile(r"^\s*\d+(?:\.\d+)?\s*(kg|t|m3|m2|m|块|个|套)\s*(/\s*m2)?\s*$",re.I)
RATIO=re.compile(r"^(kg|t|m3|m2|m|块|个|套)\s*/\s*(m2|m3|m|工日|个|套)$",re.I)
def nu(s): return (s or "").strip().lower().replace("㎡","m2").replace("m²","m2").replace("立方米","m3")
def is_qty(s):
    t=nu(s)
    if not t: return False
    return t in UW or bool(QTY.match(t)) or bool(RATIO.match(t))
MUST_TRUE =["0.2kg/m²","m3","kg","立方米","t","m2","㎡","0.5 kg/㎡","0.2kg/㎡","kg/m2"]
MUST_FALSE=["AC-20C","SMA-13","SMA-13C","AC---13","P.O 42.5","HPB300φ10","350×150","Φ32","50*25","D325×8",""]
fail=0
for s in MUST_TRUE:
    ok=is_qty(s); fail+= (not ok)
    print("  %s 必须判用量 %-12r -> %s"%("PASS" if ok else "FAIL",s,ok))
for s in MUST_FALSE:
    ok=not is_qty(s); fail+= (not ok)
    print("  %s 必须判规格 %-12r -> is_qty=%s"%("PASS" if ok else "FAIL",s,is_qty(s)))
print("\nQTY_SPEC_SELFTEST=%s 用例=%d 失败=%d"%("PASS" if fail==0 else "FAIL",len(MUST_TRUE)+len(MUST_FALSE),fail))
sys.exit(0 if fail==0 else 1)
