"""Portrait thumbnail: one definition for the published site (build_html) and the Cloud Storage transfer (photo_inventory).

The thumbnail fits into THUMB_BOX without cropping, honours EXIF orientation and is saved as optimised JPEG.
Change THUMB_SPEC together with any parameter below: it is part of the object name in the bucket.
"""
from io import BytesIO

import PIL
from PIL import Image, ImageOps

THUMB_BOX = (360, 480)
THUMB_QUALITY = 87
THUMB_SPEC = 'fit360x480-q87'


def thumbnail_bytes(source_file):
    """Return (jpeg bytes, width, height) of the thumbnail of an image: a path or a binary file object (e.g. BytesIO of bytes already read)."""
    with Image.open(source_file) as source:
        image = ImageOps.exif_transpose(source).convert('RGB')
    image.thumbnail(THUMB_BOX, Image.Resampling.LANCZOS)
    stream = BytesIO()
    image.save(stream, format='JPEG', quality=THUMB_QUALITY, optimize=True)
    return stream.getvalue(), image.width, image.height


def pillow_version():
    return PIL.__version__
