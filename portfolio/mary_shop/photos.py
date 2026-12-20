"""Local catalogue media. Telegram file IDs are reusable until the image changes."""
import hashlib
import json
import secrets
from functools import lru_cache
from pathlib import Path
from urllib.error import HTTPError
from zipfile import ZipFile, BadZipFile

IMAGES = Path(__file__).with_name("images")
PRODUCTS = {}
for path in IMAGES.glob("catalog*.zip"):
    with ZipFile(path) as archive:
        for filename in archive.namelist():
            PRODUCTS[filename.removesuffix(".jpg")] = path


@lru_cache(maxsize=12)
def asset(name):
    if not name.isalnum():
        raise ValueError("Invalid asset")
    high = IMAGES / "hi" / (name + ".jpg")
    if high.is_file():
        data = high.read_bytes()
    elif name in PRODUCTS:
        with ZipFile(PRODUCTS[name]) as archive:
            data = archive.read(name + ".jpg")
    else:
        data = (IMAGES / (name + ".jpg")).read_bytes()
    return data, hashlib.sha256(data).hexdigest()


def encode(params):
    data = params.pop("_jpg", None)
    if data is None:
        return json.dumps(params).encode(), "application/json"
    boundary = secrets.token_hex(18)
    chunks = []
    for k, v in params.items():
        value = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
        chunks.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{value}\r\n'.encode())
    chunks.extend([
        f'--{boundary}\r\nContent-Disposition: form-data; name="upload"; filename="item.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'.encode(),
        data, f"\r\n--{boundary}--\r\n".encode()
    ])
    return b"".join(chunks), "multipart/form-data; boundary=" + boundary


def present(db, call, args, mid, picture):
    caption = args["text"]
    if len(caption.encode("utf-16-le")) > 2048:
        return False
    try:
        data, digest = asset(picture)
    except (OSError, ValueError, BadZipFile, KeyError):
        return False
    row = db.execute("SELECT fid FROM photo_cache WHERE hash=?", (digest,)).fetchone()
    for cached in ([row[0], None] if row else [None]):
        media = dict(type="photo", media=cached or "attach://upload", caption=caption)
        if "\n" in caption:
            first = caption.split("\n", 1)[0]
            media["caption_entities"] = [dict(type="bold",offset=0,length=len(first.encode("utf-16-le"))//2)]
        kw = dict(chat_id=args["chat_id"], reply_markup=args["reply_markup"])
        if not cached:
            kw["_jpg"] = data
        try:
            if mid:
                result = call("editMessageMedia", message_id=mid, media=media, **kw)
            else:
                media.pop("type")
                result = call("sendPhoto", photo=media.pop("media"), **media, **kw)
        except HTTPError as exc:
            if exc.code != 400:
                raise
            if b"message is not modified" in exc.read():
                return True
            if cached:
                continue
            return False
        if isinstance(result, dict) and result.get("photo"):
            with db:
                db.execute("INSERT OR REPLACE INTO photo_cache VALUES(?,?)",
                           (digest, result["photo"][-1]["file_id"]))
        return True
    return False
