# -*- coding: utf-8 -*-
"""探测 OCR 环境可用性（用哪个解释器、哪些库在）。"""
import importlib.util, sys
print("python:", sys.executable)
for m in ("rapidocr_onnxruntime", "rapidocr", "onnxruntime", "fitz", "PIL", "numpy", "cv2"):
    try:
        print("  %-22s %s" % (m, bool(importlib.util.find_spec(m))))
    except Exception as e:
        print("  %-22s ERR %s" % (m, e))
