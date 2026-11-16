# -*- coding: utf-8 -*-
import importlib.util, json, os
spec = importlib.util.spec_from_file_location('IG', r'tools\qa\impact_gate.py')
IG = importlib.util.module_from_spec(spec); spec.loader.exec_module(IG)
print('BASELINE =', getattr(IG, 'BASELINE', None))
r = IG.scan([r'out\_验收\W3_impact'])
print('scan(W3_impact) keys =', list(r.keys()))
print(json.dumps({k: (v if not isinstance(v, list) else v[:3]) for k, v in r.items()}, ensure_ascii=False)[:600])
r2 = IG.scan([r'out\projects\real\白改黑-合盛路'])
print('scan(合盛路) fails=%d legacy=%d ok=%d' % (len(r2.get('fails', [])), len(r2.get('legacy', [])), len(r2.get('ok', []))))
