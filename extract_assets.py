"""One-time local asset preparation; only this tool reads original archives."""
import argparse, json, zlib, wave
from pathlib import Path
from zipfile import ZipFile
from PIL import Image

# Expected Namco parent-set files (not redistributed).
ROM_SIZES = {'xvi_9.2a':4096,'xvi_10.2b':8192,'xvi_11.2c':4096,
 'xvi_12.3b':4096,'xvi_13.3c':4096,'xvi_14.3d':4096,'xvi_15.4m':8192,
 'xvi_17.4p':8192,'xvi_16.4n':4096,'xvi_18.4r':8192,
 'xvi-8.6a':256,'xvi-9.6d':256,'xvi-10.6e':256,'xvi-7.4h':512,
 'xvi-6.4f':512,'xvi-4.3l':512,'xvi-5.3m':512,'xvi_5.3f':4096,'xvi_6.3j':4096}
CRC = (0x57ed9879,0xae3ba9e5,0x31e244dd,0x088c8b26,0xde60ba25,0x535cdbbc,
       0xdc2c0ecb,0xdfb587ce,0x605ca889,0x02417d19,0x5cc2727f,0x5c8796cc,
       0x3cb60975,0x22d98032,0x3a7599f0,0xfd8b9d91,0xbf906d82,0xc85b703f,0xe18cdaad)
ROM_SIZES.update({n:4096 for n in ('xvi_1.3p','xvi_2.3m','xvi_3.2m','xvi_4.2l')})
CRC += (0x09964dda,0x60ecce84,0x79754b7d,0xc7d4bbf0)

def read_roms(path):
    with ZipFile(path) as z:
        names={Path(n).name.lower():n for n in z.namelist()}
        result={}
        for (name,size),crc in zip(ROM_SIZES.items(),CRC):
            if name not in names: raise ValueError(f'Missing ROM: {name}')
            b=z.read(names[name])
            if len(b)!=size or zlib.crc32(b)!=crc: raise ValueError(f'Wrong ROM revision or damaged file: {name}')
            result[name]=b
        return result

def decode(data,count,w,h,planes,xoff,yoff,stride):
    def bit(n): return (data[n//8]>>(7-n%8))&1
    return [bytes(sum(bit(k*stride+p+yoff[y]+xoff[x])<<(len(planes)-1-i) for i,p in enumerate(planes))
                  for y in range(h) for x in range(w)) for k in range(count)]

def extract(rom_path,sound_path,out):
    r=read_roms(rom_path)
    out.mkdir(parents=True,exist_ok=True)
    a,b,c=(r[n] for n in ('xvi_9.2a','xvi_10.2b','xvi_11.2c'))
    def tile(row,col):
        addr=((col&0x7e)<<6)|(row>>1)
        meta=(((a[addr>>1]>>(4 if addr&1 else 0))&15)<<8)|b[addr]
        q=((meta&0x1ff)<<2)|((col&1)<<1)|(row&1)
        if meta&0x400: q^=1
        if meta&0x200: q^=2
        attr=c[q]; attr=(attr&0x3f)|((attr&0x40)<<1)|((attr&0x80)>>1)
        if meta&0x400: attr^=0x40
        if meta&0x200: attr^=0x80
        return attr,c[q|0x800]
    (out/'terrain_tiles.bin').write_bytes(bytes(v for row in range(256) for col in range(128) for v in tile(row,col)))
    rgb=[r[n] for n in ('xvi-8.6a','xvi-9.6d','xvi-10.6e')]
    palette=[tuple(sum(w*((p[i]>>j)&1) for j,w in enumerate((14,31,67,143))) for p in rgb) for i in range(128)]
    def lookup(lo,hi): return [(x&15)|((y&15)<<4) for x,y in zip(r[lo],r[hi])]
    (out/'palette.json').write_text(json.dumps(dict(rgb=palette,background=lookup('xvi-7.4h','xvi-6.4f'),sprites=lookup('xvi-4.3l','xvi-5.3m')),indent=2))
    def sheet(name,tiles,w,h):
        im=Image.new('L',(16*w,((len(tiles)+15)//16)*h))
        for i,p in enumerate(tiles): im.paste(Image.frombytes('L',(w,h),p),(i%16*w,i//16*h))
        im.save(out/name)
    sheet('background.png',decode(r['xvi_13.3c']+r['xvi_14.3d'],512,8,8,[0,32768],list(range(8)),[8*i for i in range(8)],64),8,8)
    sheet('characters.png',decode(r['xvi_12.3b'],512,8,8,[0],list(range(8)),[8*i for i in range(8)],64),8,8)
    extra=r['xvi_18.4r']; spr=r['xvi_15.4m']+r['xvi_17.4p']+r['xvi_16.4n']+extra+bytes(v>>4 for v in extra)+bytes(4096)
    sheet('sprites.png',decode(spr,320,16,16,[0x5000*8+4,0,4],[(x//4)*64+x%4 for x in range(16)],[(y//8)*256+(y%8)*8 for y in range(16)],512),16,16)
    main=b''.join(r[n] for n in ('xvi_1.3p','xvi_2.3m','xvi_3.2m','xvi_4.2l')); sub=r['xvi_5.3f']+r['xvi_6.3j']
    def pairs(data,start,n): return [list(data[i:i+2]) for i in range(start,start+2*n,2)]
    tables=dict(angle=list(main[0xee7:0xee7+33]), velocities={str(k):pairs(main,k,32) for k in (0x3d73,0x3db3,0x3df3,0x3e33)}, teleport=pairs(main,0x281a,5), self_explosion=pairs(main,0x27db,5), flying_types=list(main[0x3c03:0x3c83]), enemy_selection=pairs(sub,0x4d8-64,160), domogram=pairs(main,0x2fb1,32), bacura=pairs(main,0x2b5d,8))
    (out/'tables.json').write_text(json.dumps(tables,indent=2))
    areas=[]
    for area in range(1,17):
        p=int.from_bytes(sub[0x1000+2*(area-1):0x1002+2*(area-1)],'little')
        start=p; end=int.from_bytes(sub[0x1000+2*area:0x1002+2*area],'little') if area<16 else len(sub)
        records=[]
        while p<end-1 and sub[p]!=0x0d:
            row,k=sub[p:p+2]; h=sub[0x6aa+k-1]
            n=3+2*sub[p+4] if h==15 else 2 if h==1 else 0 if h in (3,4,5,7,14,18,19,20,21,23) else 1
            records.append([p,row,k,h,list(sub[p+2:p+2+n])]); p+=2+n
        if sub[p]!=0x0d: raise ValueError(f'Area {area} missing end marker')
        areas.append(dict(start=start,terminal=p,end=end,records=records))
    (out/'areas.json').write_text(json.dumps(areas,indent=2))
    if sound_path:
        sounds=out/'sounds'; sounds.mkdir(exist_ok=True)
        with ZipFile(sound_path) as z:
            for n in z.namelist():
                if '/assets/sounds/' in n and n.lower().endswith('.wav'):
                    target=sounds/Path(n).name; target.write_bytes(z.read(n))
                    with wave.open(str(target),'rb') as wav: assert wav.getnframes()>0
    print(f'Prepared {out} ({sum(len(x["records"]) for x in areas)} events).')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('rom',type=Path); p.add_argument('sounds',type=Path,nargs='?'); p.add_argument('--out',type=Path,default=Path(__file__).resolve().parent/'assets')
    args=p.parse_args(); extract(args.rom,args.sounds,args.out)
if __name__=='__main__': main()
