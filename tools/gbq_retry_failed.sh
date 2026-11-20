#!/bin/bash
cd "D:/dsh/计价软件" || exit 1
PY="D:/工作/audit/.venv/Scripts/python.exe"
LOG="D:/dsh/计价软件/_tmp/retry_failed.log"; : > "$LOG"
list=(
"3综合实践大楼屋面钢架工程"
"景德镇陶瓷大学湘湖小区扩建工程设计采购施工总承包-19#本科生宿舍楼现场签证工作联系单001"
"景德镇陶瓷大学湘湖小区扩建工程设计采购施工总承包-19#本科生宿舍楼现场签证工作联系单003"
"景德镇陶瓷大学湘湖校区扩建工程设计采购施工总承包市政配套工程005"
"景德镇陶瓷大学湘湖校区扩建工程设计采购施工总承包第二教学实践楼002"
"浮梁县峙滩镇小源村(金家坞)安置点北侧边坡生态防护工程-审核稿"
"研究生宿舍楼签证单6"
"研究生宿舍楼签证单9"
"董钢结构"
"车库楼梯出入口玻璃雨棚"
"隧道段液压井盖及爬梯"
)
n=0
for name in "${list[@]}"; do
  n=$((n+1)); echo "[$n] START $name" >> "$LOG"
  powershell.exe -NoProfile -Command "Get-Process GBQ4 -ErrorAction SilentlyContinue | Stop-Process -Force" >/dev/null 2>&1
  sleep 3
  powershell.exe -NoProfile -Command "Start-Process -FilePath 'D:\Program Files (x86)\GrandSoft\GBQ\4.0\Bin\GBQ4.exe' -ArgumentList '\"D:/dsh/计价软件/out/gbq4_export/_src/$name.GBQ4\"'"
  sleep 15
  PYTHONUTF8=1 timeout 200 "$PY" -B -X utf8 _tmp/prep3.py >> "$LOG" 2>&1
  PYTHONUTF8=1 timeout 180 "$PY" -B -X utf8 tools/gbq_tick_export.py "D:\\dsh\\计价软件\\samples\\导出\\all\\$name" --rows 5,6,7 >> "$LOG" 2>&1
  if find "samples/导出/all/$name" -name '*.xls' 2>/dev/null | grep -q .; then echo "[$n] OK $name" >> "$LOG"; else echo "[$n] FAIL $name" >> "$LOG"; fi
done
echo DONE >> "$LOG"
