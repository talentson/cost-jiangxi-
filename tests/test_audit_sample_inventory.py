from pathlib import Path

from tools.qa.inventory_audit_sample import inventory


def test_inventory_hashes_classifies_and_reports_missing(tmp_path: Path):
    (tmp_path / "合同.pdf").write_bytes(b"contract")
    nested = tmp_path / "结算"
    nested.mkdir()
    (nested / "签证01.pdf").write_bytes(b"visa")

    result = inventory(tmp_path)

    assert result == {
        "file_count": 2,
        "files": [
            {
                "path": "合同.pdf",
                "type": "pdf",
                "bytes": 8,
                "sha256": "cc8321d6375c494d043fdd0260f21bc0ec51dacc9f6abb7f909cdcd3041b78bf",
                "category": "合同",
            },
            {
                "path": str(Path("结算") / "签证01.pdf"),
                "type": "pdf",
                "bytes": 4,
                "sha256": "e759968ca9278b8dde9f515ff1957813343dc35dbd2e5f68b38b5a17e29fe541",
                "category": "签证",
            },
        ],
        "categories": {
            "合同": 1,
            "清单": 0,
            "图纸": 0,
            "变更": 0,
            "洽商": 0,
            "签证": 1,
            "材料": 0,
        },
        "missing": ["清单", "图纸", "变更", "洽商", "材料"],
    }
