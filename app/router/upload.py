import os
import re
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, ImageOps

from app.core.access import current_id
from app.util.response import Result

router = APIRouter(tags=["探店图片"])
MAX_BYTES = 5 * 1024 * 1024
NAME = re.compile(r"([1-9][0-9]*)-[0-9a-f]{32}\.jpg")
PREFIX = "/media/blog/"


def folder():
    return Path(os.getenv("BLOG_MEDIA_DIR", "uploads/blog"))


@router.post("/upload/blog")
def upload(request: Request, file: UploadFile):
    raw = file.file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "图片不能超过 5 MiB")
    try:
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as src:
            if src.width * src.height > 16_000_000:
                raise HTTPException(413, "图片像素过多")
            image = ImageOps.exif_transpose(src).convert("RGB")
            image.thumbnail((2400, 2400))
    except (OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(422, "图片格式无效")
    name = f"{current_id(request)}-{uuid4().hex}.jpg"
    folder().mkdir(parents=True, exist_ok=True)
    image.save(folder() / name, format="JPEG", quality=88)
    return Result.success(data=PREFIX + name)


@router.get("/media/blog/{name}")
def read_image(name: str):
    if not NAME.fullmatch(name) or not (folder() / name).is_file():
        raise HTTPException(404, "图片不存在")
    return FileResponse(folder() / name, media_type="image/jpeg")


@router.delete("/upload/blog/delete")
def remove(request: Request, name: str):
    match = NAME.fullmatch(name.removeprefix(PREFIX))
    if not match or int(match[1]) != current_id(request):
        raise HTTPException(403, "只能删除自己的图片")
    (folder() / match[0]).unlink(missing_ok=True)
    return Result.success()
