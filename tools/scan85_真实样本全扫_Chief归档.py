import zipfile, zlib, os, glob, struct
S=r"D:\dsh\计价软件\samples\GBQ样本"
rows=[]
files=sorted(glob.glob(os.path.join(S,"*.GBQ*")))
for p in files:
    name=os.path.basename(p)
    ext=os.path.splitext(p)[1].upper()
    entry_total=0; hit=0; ok=0; outsum=0
    hdrlens=set()
    try:
        z=zipfile.ZipFile(p)
    except Exception as e:
        rows.append((name,ext,"NOTZIP",0,0,0,0,set())); continue
    for n in z.namelist():
        if not n.upper().endswith(".GSP"): continue
        try: b=z.read(n)
        except Exception: continue
        entry_total+=1
        if b[:1]==b"\x0d" and b[1:14].rstrip(b"\x00")==b"GSPModel File":
            hdrlens.add(struct.unpack("<I",b[14:18])[0])
        pos=0
        while True:
            i=b.find(b"\x78\x9c",pos)
            if i<0: break
            pos=i+1; hit+=1
            if hit>5000: break
            try:
                out=zlib.decompressobj(15).decompress(b[i:],8*1024*1024)
            except Exception: out=None
            if out and len(out)>=16:
                ok+=1; outsum+=len(out)
    z.close()
    rows.append((name,ext,"OK" if ok else ("HIT" if hit else "NOZ"),entry_total,hit,ok,outsum,hdrlens))

print(f"{'文件':52} {'格式':6} {'GSP':>3} {'78_9c':>6} {'可解':>5} {'解出B':>8}  头长")
for r in rows:
    name,ext,st,et,h,o,ob,hl=r
    disp=name if len(name)<=50 else name[:49]+"…"
    print(f"{disp:52} {ext:6} {et:>3} {h:>6} {o:>5} {ob:>8}  {sorted(hl)}")

print("\n== 汇总 ==")
from collections import Counter
c=Counter((r[1],r[2]) for r in rows)
print(c)
print("可解样本数:", sum(1 for r in rows if r[5]>0), "/", len(rows))
print("头长分布:", Counter(tuple(sorted(r[7])) for r in rows))
