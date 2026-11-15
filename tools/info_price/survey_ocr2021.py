# -*- coding: utf-8 -*-
"""勘察 2021 期 OCR 文本结构：分节标记、页头、城市分布、行形态统计。"""
import json
import re
import sys
from pathlib import Path

TXT = Path(r"D:\dsh\计价软件\out\信息价\ocr2021\江西省材料价格参考信息2021年第1期.ocr.txt")
lines = TXT.read_text(encoding="utf-8").splitlines()

sec_re = re.compile(r"^[一二三四五六七八九十]+、")
head_re = re.compile(r"江西省(\d{4})年(\d+)月建设工程材料综合信息价")
pages = [i for i, s in enumerate(lines) if s.startswith("===== 第")]
print("lines", len(lines), "pages", len(pages))

print("\n--- 分节标记 ---")
secs = [(i, s) for i, s in enumerate(lines) if sec_re.match(s)]
for i, s in secs[:60]:
    print(i, s)
print("sec_total", len(secs))

print("\n--- 页头 ---")
heads = [(i, s) for i, s in enumerate(lines) if head_re.search(s)]
for i, s in heads[:20]:
    m = head_re.search(s)
    print(i, m.group(1), m.group(2), s)
print("head_total", len(heads))

print("\n--- 城市命中 ---")
cities = ["南昌", "景德镇", "赣州", "九江", "上饶", "宜春", "吉安", "抚州", "萍乡", "新余", "鹰潭"]
for c in cities:
    n = sum(1 for s in lines if c in s)
    print(c, n)

print("\n--- 数字块形态统计 ---")
num = re.compile(r"^\d+(\.\d+)?$")
pct = re.compile(r"^\d{1,2}%$")
ints = sums = 0
prices = []
for s in lines:
    if pct.match(s):
        continue
    if num.match(s):
        if "." in s:
            sums += 1
            prices.append(float(s))
        else:
            ints += 1
print("整数块", ints, "小数字块", sums)
print("价格样例", prices[:10])

print("\n--- 单位词频（前 25）---")
from collections import Counter
units = Counter()
for s in lines:
    t = s.strip()
    if t in {"米", "个", "套", "台", "t", "kg", "m", "m2", "m3", "块", "张", "只", "根", "副", "组", "樘", "扇", "吨", "千米", "m²", "m³", "kg/m", "元/m²", "株", "丛", "袋", "桶", "卷", "件", "片", "座", "处", "眼"}:
        units[t] += 1
for k, v in units.most_common(25):
    print(k, v)

print("\n--- 疑似行（价格+税率相邻）计数 ---")
rows = 0
for i in range(len(lines) - 1):
    a, b = lines[i].strip(), lines[i + 1].strip()
    if re.match(r"^\d+\.\d{1,3}$", a) and pct.match(b):
        rows += 1
print("price+tax 相邻对", rows) 
