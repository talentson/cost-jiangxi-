from __future__ import annotations

import hashlib
from pathlib import Path

CATEGORY_WORDS = {
    "合同": ("合同", "协议书"),
    "清单": ("清单", "BOQ"),
    "图纸": ("图", "dwg", "pdf"),
    "变更": ("变更", "设计变更"),
    "洽商": ("洽商", "技术核定"),
    "签证": ("签证", "现场签证"),
    "材料": ("认价", "信息价", "材料价"),
}
CATEGORY_MATCH_ORDER = ("合同", "清单", "变更", "洽商", "签证", "材料", "图纸")


def inventory(root: Path) -> dict:
    """Read local files and return deterministic hashes, categories and gaps."""
    files = []
    categories = {key: 0 for key in CATEGORY_WORDS}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        data = path.read_bytes()
        name = path.name.lower()
        category = "其他"
        for key in CATEGORY_MATCH_ORDER:
            words = CATEGORY_WORDS[key]
            if any(word.lower() in name for word in words):
                category = key
                categories[key] += 1
                break
        files.append({
            "path": str(path.relative_to(root)),
            "type": path.suffix.lower().lstrip("."),
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "category": category,
        })
    return {
        "file_count": len(files),
        "files": files,
        "categories": categories,
        "missing": [key for key, count in categories.items() if count == 0],
    }
