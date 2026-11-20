#!/bin/bash
# 一次性导出全部 GBQ4 工程的门表-09：逐本 启动→打开→报表→勾表→导出，失败继续。
cd "D:/dsh/计价软件" || exit 1
PY="D:/工作/audit/.venv/Scripts/python.exe"
OUT="D:/dsh/计价软件/samples/导出/all"
LOG="D:/dsh/计价软件/_tmp/export_all.log"
: > "$LOG"
ok=0; fail=0; skip=0; n=0
for f in out/gbq4_export/_src/*.GBQ4; do
  name=$(basename "$f" .GBQ4)
  n=$((n+1))
  if ls -d samples/导出/all/"$name" >/dev/null 2>&1 && find samples/导出/all/"$name" -name '*.xls' | grep -q .; then
    echo "[$n] SKIP $name" >> "$LOG"; skip=$((skip+1)); continue
  fi
  echo "[$n] START $name" >> "$LOG"
  powershell.exe -NoProfile -Command "Get-Process GBQ4 -ErrorAction SilentlyContinue | Stop-Process -Force" >/dev/null 2>&1
  sleep 3
  powershell.exe -NoProfile -Command "Start-Process -FilePath 'D:\Program Files (x86)\GrandSoft\GBQ\4.0\Bin\GBQ4.exe' -ArgumentList '\"D:/dsh/计价软件/out/gbq4_export/_src/$name.GBQ4\"'"
  sleep 12
  PYTHONUTF8=1 timeout 150 "$PY" -B -X utf8 _tmp/prep2.py >> "$LOG" 2>&1
  PYTHONUTF8=1 timeout 150 "$PY" -B -X utf8 tools/gbq_tick_export.py "D:\\dsh\\计价软件\\samples\\导出\\all\\$name" --rows 5,6 >> "$LOG" 2>&1
  if find samples/导出/all/"$name" -name '*.xls' 2>/dev/null | grep -q .; then
    echo "[$n] OK   $name" >> "$LOG"; ok=$((ok+1))
  else
    echo "[$n] FAIL $name" >> "$LOG"; fail=$((fail+1))
  fi
done
echo "TOTAL n=$n ok=$ok fail=$fail skip=$skip" >> "$LOG"
