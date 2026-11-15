# -*- coding: utf-8 -*-
"""pytest 根配置：把仓库根加入 sys.path，使 `tools.*` 可导入。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
