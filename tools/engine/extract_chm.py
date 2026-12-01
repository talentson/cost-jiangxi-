import os, sys, shutil, subprocess, time, tempfile
sys.stdout.reconfigure(encoding="utf-8")

B = r"D:\Program Files (x86)\GrandSoft\数据库\江西"
DST = r"D:\dsh\计价软件\out\chm"
WORK = tempfile.mkdtemp(prefix="cw_", dir=r"C:\Windows\Temp")
CREATE_NO_WINDOW = 0x08000000

shutil.rmtree(DST, ignore_errors=True)
os.makedirs(DST, exist_ok=True)

chms = []
for root, ds, fs in os.walk(B):
    for f in fs:
        if f.lower().endswith(".chm"):
            chms.append(os.path.join(root, f))
chms.sort()
print("CHM found:", len(chms), flush=True)

ok = 0
for i, chm in enumerate(chms, 1):
    label = os.path.splitext(os.path.basename(chm))[0]
    src = os.path.join(WORK, "s%d.chm" % i)
    out = os.path.join(WORK, "o%d" % i)
    shutil.copyfile(chm, src)
    os.makedirs(out, exist_ok=True)
    try:
        subprocess.run([r"C:\Windows\hh.exe", "-decompile", out, src],
                       timeout=25, capture_output=True, creationflags=CREATE_NO_WINDOW)
    except Exception as e:
        print("  %2d RUNERR %s :: %s" % (i, label, type(e).__name__), flush=True)
        continue
    time.sleep(1.0)
    n = sum(len(fs2) for _, _, fs2 in os.walk(out))
    if n == 0:
        print("  %2d FAIL   %s" % (i, label), flush=True)
        continue
    target = os.path.join(DST, "%02d_%s" % (i, label))
    shutil.copytree(out, target, dirs_exist_ok=True)
    sz = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs2 in os.walk(target) for f in fs2)
    print("  %2d OK  %4d files  %7.2f MB  %s" % (i, n, sz / 1048576, label), flush=True)
    ok += 1

total = sum(len(fs) for _, _, fs in os.walk(DST))
print("DONE books=%d files=%d" % (ok, total), flush=True)
