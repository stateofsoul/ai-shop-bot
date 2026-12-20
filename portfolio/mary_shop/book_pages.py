"""Extract catalogue product illustrations from the December 2026 Russian PDF."""
from pathlib import Path
import hashlib
import json
from zipfile import ZipFile

def grid(rows):
    return [(x+1,top,x+89,bottom) for top,bottom in rows for x in (23,114,205,296)]

def regions():
    areas = [(24,87,204,205)]*2+[(207,87,387,205)]*2+[(24,358,204,482)]*2+[(207,358,387,482)]
    a=grid([(56,161),(234,340),(415,518)])
    del a[6]
    for i in [0,6]:
        a[i]=(a[i][0]+17,*a[i][1:])
    areas+=a
    a=grid([(57,118),(187,257),(325,383),(450,511)])
    a[0]=(40,57,112,118)
    a[3]=(297,57,387,252)
    a[12]=(48,450,112,511)
    areas+=a[:7]+a[8:10]+a[12:]
    a=grid([(56,121),(189,256),(323,385),(448,523)])
    a[0]=(41,46,113,121)
    a[1]=(116,46,203,121)
    a[2]=(224,56,294,121)
    a[7]=(297,202,386,368)
    a[10]=(224,327,295,385)
    a[13]=(132,444,203,523)
    areas+=a[:11]+a[12:]
    a=grid([(60,155),(235,338),(417,515)])
    a[0]=(41,60,112,155)
    a[7]=(315,235,386,338)
    areas+=a[:11]
    a=grid([(64,120),(192,252),(316,391)])
    a[0]=(49,64,112,120)
    a[3]=(298,56,387,120)
    a[6]=(234,182,295,252)
    a[7]=(298,182,387,252)
    areas+=a[:11]
    a=grid([(46,162),(226,338),(397,505)])
    a[0]=(40,46,112,162)
    areas+=a
    a=grid([(46,157),(235,341),(417,502)])
    a[0]=(41,46,113,157)
    a[2]=(224,46,294,157)
    a[5]=(116,267,295,344)
    areas+=[a[0]]+a[:6]+a[7:]
    a=grid([(46,111),(179,245),(315,384),(449,517)])
    a[9]=(133,315,204,384)
    areas+=a
    a=grid([(46,161),(225,338),(402,500)])
    a[0]=(41,46,113,161)
    areas+=a
    a=grid([(44,113),(184,251),(309,386),(448,519)])
    for i in (5,6,7):
        a[i]=(a[i][0],173,a[i][2],251)
    areas+=a
    a=grid([(46,118),(172,246),(312,380),(441,514)])
    a[0]=(41,46,112,118)
    a[2]=(207,45,295,240)
    a[3]=(298,45,387,240)
    a[8]=(24,327,112,510)
    a[13]=(132,441,204,514)
    return areas+[a[i] for i in (0,1,4,5,2,3,8,9,10,11,13,14,15)]

def artwork():
    # PDF image and form names, in the order of collection.json.
    def seq(n):
        return [str(i) for i in range(n)]
    return {
        40: ["F0"]*2+["F1 0"]*2+["F2"]*2+["F3"],
        41: seq(6)+seq(12)[7:],
        42: ["0","F0"]+seq(8)[1:]+seq(13)[9:],
        43: seq(5)+["5 6","7","8","9 10 11 12","13 14"]+seq(20)[15:],
        44: seq(11), 45:seq(11),
        46: ["F0 0 1","F1 2 3","F2 4 5"]+seq(12)[6:]+["F3","F4","12"],
        47: ["0"]+seq(6)+["6 7 8"]+seq(13)[9:],
        48: seq(3)+[f"F{i} {i+3}" for i in range(6)]+seq(16)[9:],
        49: [f"{i} {i+1}" for i in range(0,16,2)]+seq(20)[16:],
        50: seq(10)[5:]+["4","3","1","0","2","10 11","12 13"]+[f"F{i} {i+14}" for i in range(4)],
        51: ["0","1","4","5","2","3"]+seq(13)[6:],
    }


def render(source):
    import fitz
    import re
    data=json.loads(Path("collection.json").read_text(encoding="utf8"))
    with fitz.open(source) as doc:
        for page,objects in artwork().items():
            sheet=doc[page-1]
            # Extract the selected product layer only. Preserve PDF transforms and masks.
            stream=re.sub(rb"\bBT\b.*?\bET\b",b"",sheet.read_contents(),flags=re.S)
            stream=re.sub(rb"(?<!\S)(?:f|F|S|s|B|b)\*?(?!\S)",b"n",stream)
            xref=sheet.get_contents()[0]
            assert len(sheet.get_contents())==1
            targets=[(k,r) for (k,d),r in zip(data.items(),regions(),strict=True) if d["p"]==page]
            with ZipFile(f"images/catalog{page}.zip","w") as archive:
                for (sku,rect),names in zip(targets,objects,strict=True):
                    keep={("Fm"+i[1:] if i.startswith("F") else "Im"+i).encode() for i in names.split()}
                    selected=re.sub(rb"/(Im[0-9]+|Fm[0-9]+)\s+Do",lambda m:m[0] if m[1] in keep else b"",stream)
                    doc.update_stream(xref,selected)
                    sheet=doc.reload_page(sheet)
                    box=fitz.Rect(rect)+(-10,-10,10,10)
                    pix=sheet.get_pixmap(matrix=fitz.Matrix(4,4),clip=box)
                    archive.writestr(sku+".jpg",pix.tobytes("jpg",jpg_quality=95))

if __name__=="__main__":
    import sys
    source=Path(sys.argv[1])
    if hashlib.md5(source.read_bytes(),usedforsecurity=False).hexdigest()!="044974d817b5dfa9f404756cac8d8827":
        raise ValueError("Unexpected edition")
    render(source)
