#!/bin/bash
# 单本 GBQ4 → 表-09：导出 + 校验（入库另跑 ingest_table09_dir.py）
# 用法：bash tools/gbq_export_one.sh "out/gbq4_export/_src/XXX.GBQ4" "D:/dsh/计价软件/samples/导出/all/XXX"
set -u
cd "D:/dsh/计价软件" || exit 1
PY="D:/工作/audit/.venv/Scripts/python.exe"
SRC="$1"; OUT="${2:-}"
[ -z "$OUT" ] && OUT="D:/dsh/计价软件/samples/导出/pipeline/$(basename "$SRC" .GBQ4)"
mkdir -p "$OUT"
powershell.exe -NoProfile -Command "Get-Process GBQ4 -ErrorAction SilentlyContinue | Stop-Process -Force" >/dev/null 2>&1
sleep 3
powershell.exe -NoProfile -Command "Start-Process -FilePath 'D:\Program Files (x86)\GrandSoft\GBQ\4.0\Bin\GBQ4.exe' -ArgumentList '\"$SRC\"'"
sleep 14
PYTHONUTF8=1 timeout 260 "$PY" -B -X utf8 tools/gbq_prep.py
PYTHONUTF8=1 timeout 300 "$PY" -B -X utf8 tools/gbq_tick_export.py "$OUT" --rows 5,6,7
find "$OUT" -name '*.xls' | head -1
