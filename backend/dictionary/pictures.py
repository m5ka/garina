"""The picture library: checking, re-encoding and storing pictures, serving them.

Every upload is decoded and written out again by Pillow as WebP, so what is served is always a
plain image made here: no metadata (a phone photo's location goes), no scripts (SVG is refused),
nothing but JPEG, PNG, WebP or GIF accepted. Files are named after a random hex string and never
change (a replaced picture gets a new name), so browsers may keep them for good.
"""

import secrets
import warnings
from io import BytesIO
from pathlib import Path

from django.conf import settings

MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 50_000_000  # a 7000 × 7000 photo; more is refused before decoding
FORMATS = {"JPEG", "PNG", "WEBP", "GIF"}
LARGE = 1600  # longest side of the picture shown when opened
THUMB = 480  # longest side of the thumbnail (shown at up to ~240 px)


class PictureError(ValueError):
    pass


def folder() -> Path:
    path = Path(settings.GARINA_PICTURES_DIR)
    path.mkdir(parents=True, exist_ok=True)
    return path


def path_for(name: str, thumb: bool = False) -> Path:
    return folder() / f"{name}{'-t' if thumb else ''}.webp"


def url_for(name: str, thumb: bool = False) -> str:
    return f"/api/picture-files/{name}{'-t' if thumb else ''}.webp"


def _write(image, size: int, quality: int, target: Path) -> tuple[int, int]:
    copy = image.copy()
    copy.thumbnail((size, size))
    buffer = BytesIO()
    copy.save(buffer, "WEBP", quality=quality, method=4)
    partial = target.with_suffix(".partial")
    partial.write_bytes(buffer.getvalue())
    partial.replace(target)
    return copy.size


def _store_files(upload) -> dict:
    """Check and re-encode an uploaded file (anything with .read() and .size), and write it under
    a new name; returns the Picture fields that describe the files."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    if upload.size > MAX_BYTES:
        raise PictureError(f"The file is too large (at most {MAX_BYTES // (1024 * 1024)} MB).")
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            image = Image.open(upload, formats=sorted(FORMATS))  # no other decoder sees the file
            if image.format not in FORMATS:
                raise PictureError("Only JPEG, PNG, WebP and GIF pictures can be added.")
            image.load()  # first frame of an animation
    except PictureError:
        raise
    except UnidentifiedImageError:
        raise PictureError("Only JPEG, PNG, WebP and GIF pictures can be added.") from None
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise PictureError("The picture has too many pixels.") from None
    except Exception:  # anything Pillow cannot read
        raise PictureError("That file is not a picture that can be read.") from None

    image = ImageOps.exif_transpose(image)  # phone photos: turned the right way up
    has_alpha = image.mode in ("RGBA", "LA", "PA") or (image.mode == "P" and "transparency" in image.info)
    image = image.convert("RGBA" if has_alpha else "RGB")

    name = secrets.token_hex(16)
    width, height = _write(image, LARGE, 85, path_for(name))
    thumb_width, thumb_height = _write(image, THUMB, 80, path_for(name, thumb=True))
    return {"name": name, "width": width, "height": height, "thumb_width": thumb_width, "thumb_height": thumb_height}


def _delete_files(name: str) -> None:
    for thumb in (False, True):
        path_for(name, thumb).unlink(missing_ok=True)


def store_upload(upload, *, user=None, **details):
    """Keep an uploaded file as a new Picture, with ``details`` (title, author, licence …) set."""
    from .models import Picture

    return Picture.objects.create(**_store_files(upload), uploaded_by=user, **details)


def replace_file(picture, upload) -> None:
    """Put another file in a picture's place, everywhere it is used; its details stay. The new
    file has a new name, since browsers keep the old one for good."""
    old, files = picture.name, _store_files(upload)
    for field, value in files.items():
        setattr(picture, field, value)
    picture.save(update_fields=list(files))
    _delete_files(old)


def delete(picture) -> None:
    _delete_files(picture.name)
    picture.delete()


DETAILS = ("title", "description", "translation", "author", "licence", "licence_url", "source_url")


def serialize(picture, *, uses=None) -> dict:
    out = {"id": picture.id, "url": url_for(picture.name), "thumb": url_for(picture.name, thumb=True),
           "width": picture.width, "height": picture.height,
           "thumb_width": picture.thumb_width, "thumb_height": picture.thumb_height,
           "attribution_required": picture.attribution_required,
           **{k: getattr(picture, k) for k in DETAILS}}
    if uses is not None:
        out["uses"] = uses
    return out


def serialize_thumbnail(picture) -> dict | None:
    return picture and {"url": url_for(picture.name, thumb=True), "width": picture.thumb_width, "height": picture.thumb_height}


def serialize_use(link) -> dict:
    """A picture as a meaning shows it: its own caption (and translation), else the picture's."""
    return {**serialize(link.picture), "caption": link.caption, "caption_translation": link.translation,
            "default_caption": link.picture.description, "default_translation": link.picture.translation}
