# -*- coding: utf-8 -*-
"""B 轨第 3 步（只读取证）：
1) GSPEngine.dll 完整导入 DLL 列表（看是否依赖 GLDCrypt/GLDZip）
2) GSPEngine.dll 中 '1234567812345678' / '12345678' 附近的字符串上下文
3) GLDCrypt.dll 导出函数表（加解密入口）
4) GLDZip.dll 导出函数表
"""
import os, struct, re, io

DLL = r"D:\dsh\计价软件\out\dll"
OUT = r"D:\dsh\计价软件\out"

def u16(b,o): return struct.unpack_from('<H',b,o)[0]
def u32(b,o): return struct.unpack_from('<I',b,o)[0]

def pe(b):
    e=u32(b,0x3C); coff=e+4; nsec=u16(b,coff+2); optsz=u16(b,coff+16); opt=coff+20
    plus=u16(b,opt)==0x20b
    dd=opt+(112 if plus else 96); nrva=u32(b,dd-4)
    dirs={i:(u32(b,dd+i*8),u32(b,dd+i*8+4)) for i in range(min(nrva,16))}
    secs=[]; so=opt+optsz
    for i in range(nsec):
        s=so+i*40; name=b[s:s+8].rstrip(b'\0').decode('latin-1')
        vsize,vaddr,rawsz,rawptr=struct.unpack_from('<IIII',b,s+8)
        secs.append((name,vaddr,vsize,rawptr,rawsz))
    def r2o(rva):
        for name,vaddr,vsize,rawptr,rawsz in secs:
            if vaddr<=rva<vaddr+max(vsize,rawsz): return rawptr+(rva-vaddr)
        return None
    return plus,dirs,r2o

def imports(b,dirs,r2o):
    out={}
    rva,_=dirs.get(1,(0,0))
    if not rva: return out
    off=r2o(rva)
    while True:
        ilt=u32(b,off); nr=u32(b,off+12); oft=u32(b,off+16)
        if not (ilt or nr): break
        no=r2o(nr); dll=b[no:b.index(b'\0',no)].decode('latin-1')
        names=[]; th=ilt or oft; to=r2o(th) if th else None
        if to:
            k=0; step=8
            while True:
                val=struct.unpack_from('<Q',b,to+k*step)[0]
                if val==0: break
                if not (val>>63):
                    ho=r2o(val&0x7fffffff)
                    if ho: names.append(b[ho+2:b.index(b'\0',ho+2)].decode('latin-1'))
                k+=1
        out[dll]=names; off+=20
    return out

def exports(b,dirs,r2o):
    rva,size=dirs.get(0,(0,0))
    if not rva: return []
    off=r2o(rva)
    nnames=u32(b,off+24); names_rva=u32(b,off+32)
    no=r2o(names_rva) if names_rva else None
    out=[]
    if no:
        for i in range(min(nnames,600)):
            nr=u32(b,no+i*4); o=r2o(nr)
            if o: out.append(b[o:b.index(b'\0',o)].decode('latin-1'))
    return out

def ctx(b, off, span=200):
    seg=b[max(0,off-span):off+span]
    strs=re.findall(rb'[ -~]{4,}', seg)
    return [s.decode('latin-1') for s in strs][:40]

buf=io.StringIO()
for name in ('GSPEngine.dll','GLDCrypt.dll','GLDZip.dll','GSP.dll'):
    p=os.path.join(DLL,name)
    if not os.path.exists(p):
        buf.write('MISSING %s\n'%name); continue
    b=open(p,'rb').read()
    plus,dirs,r2o=pe(b)
    imps=imports(b,dirs,r2o)
    buf.write('\n######## %s\n  依赖 DLL: %s\n' % (name, ', '.join(sorted(imps))))
    for d in imps:
        if re.search(r'crypt|zip|zlib|ssl|gsp|gld', d, re.I):
            buf.write('   * %s: %s\n' % (d, ', '.join(imps[d][:20])))
    exp=exports(b,dirs,r2o)
    if exp:
        buf.write('  导出(%d): %s\n' % (len(exp), ', '.join(exp[:40])))
    for lit in (b'1234567812345678', b'0123456789abcdef'):
        i=b.find(lit)
        if i>=0:
            buf.write('  字面量 %r @ 0x%X 附近字符串:\n    %s\n' % (lit, i, ctx(b,i)))

txt=buf.getvalue()
open(os.path.join(OUT,'dll_evidence.txt'),'w',encoding='utf-8').write(txt)
print(txt)
