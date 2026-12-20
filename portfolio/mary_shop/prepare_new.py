"""Fetch full product photos from Mary Kay Russia. No PDF thumbnails or upscaling."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen
import json
import io
from PIL import Image, ImageChops, ImageStat

def quality(im):
    if min(im.size)<800 or im.width!=im.height:
        raise ValueError(f"invalid resolution {im.size}")
    sample=im.convert("RGB").resize((640,640),Image.Resampling.LANCZOS)
    delta=ImageChops.difference(sample,Image.new("RGB",sample.size,"white")).convert("L")
    box=delta.point(lambda x:255 if x>28 else 0).getbbox()
    if not box or min(box[0],box[1],640-box[2],640-box[3])<6:
        raise ValueError(f"empty or cut off {box}")
    if max(box[2]-box[0],box[3]-box[1])<260:
        raise ValueError("product too small")
    gray=sample.convert('L').crop(box)
    edges=ImageChops.difference(gray,ImageChops.offset(gray,1,0)).crop((1,1,gray.width,gray.height))
    hist=edges.histogram()
    count=sum(hist[32:])
    if count<60 or count<sum(hist[5:])*0.008:
        raise ValueError(f"low contrast edges {count}")
    return box,count

def transcode(data):
    with Image.open(io.BytesIO(data)) as original:
        original.load()
        quality(original)
        # Telegram photo transport uses JPEG. Keep the entire frame.
        im=original.convert('RGB')
        im.thumbnail((1280,1280),Image.Resampling.LANCZOS)
        out=io.BytesIO()
        im.save(out,format='JPEG',quality=95,subsampling=0,optimize=True)
        result=out.getvalue()
        info=quality(Image.open(io.BytesIO(result)))
        return result,info

def prepare(entry):
    sku,item=entry
    url=item['url']
    if not url.startswith('https://r1g1z1.p20s3.linx.ru/25_S3_23758514%3Amk-main/pim_temp/'):
        raise ValueError("Unexpected photo origin")
    for attempt in range(2):
        try:
            with urlopen(url,timeout=22) as response:
                raw=response.read(8000001)
            if len(raw)>8000000:
                raise ValueError("unexpected file size")
            jpg,info=transcode(raw)
            print('QA photo',sku,info,sha256(jpg).hexdigest()[:12],flush=True)
            Path('hi',sku+'.jpg').write_bytes(jpg)
            return sha256(jpg).digest()
        except ValueError as exc:
            print("QA rejected",sku,exc,flush=True)
            break
        except Exception as exc:
            print("QA download",sku,type(exc).__name__,str(exc)[:65],flush=True)
    return None

if __name__=="__main__":
    manifest=json.loads(Path("new_photos.json").read_text())
    Path('hi').mkdir(exist_ok=True)
    with ThreadPoolExecutor(5) as pool:
        hashes=list(pool.map(prepare,manifest.items()))
    if None in hashes or len(set(hashes))!=len(manifest):
        raise SystemExit("Missing or repeated photo")
    print("QA verified",len(hashes),flush=True)
