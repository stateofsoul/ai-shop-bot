"""Render only the product section of the matching Russian catalogue at build time."""
from pathlib import Path
import hashlib
from urllib.request import urlopen


def render(source, dest):
    import pymupdf
    with pymupdf.open(stream=source, filetype="pdf") as doc:
        if len(doc) != 52:
            raise ValueError("Unexpected edition")
        for number in range(40,52):
            page = doc[number-1]
            pix = page.get_pixmap(matrix=pymupdf.Matrix(3,3), alpha=False)
            pix.save(str(dest/f"page{number}.jpg"),jpg_quality=91)


if __name__ == "__main__":
    from bot import BOOK
    dest=Path("pages")
    dest.mkdir(exist_ok=True)
    try:
        with urlopen(BOOK,timeout=24) as response:
            data=response.read(14168310)
        if len(data)!=14168309 or hashlib.md5(data,usedforsecurity=False).hexdigest()!="044974d817b5dfa9f404756cac8d8827":
            raise ValueError("Catalogue has changed")
        render(data,dest)
    except Exception as exc:
        print("Catalogue page links only:",type(exc).__name__)
