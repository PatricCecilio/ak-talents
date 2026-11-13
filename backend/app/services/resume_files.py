"""What a résumé file really is (by its content, not its name), and photos without their metadata.

Accepted: PDF, DOC (Word 97-2003), DOCX, JPG and PNG, up to 5 MB. The extension only picks the upload's
Content-Type; the decision is made here, on the bytes that actually reached the bucket.
"""

import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass

MAX_RESUME_BYTES = 5 * 1024 * 1024
# Photos are re-encoded (to drop EXIF/GPS); refuse absurd dimensions before decoding (decompression bombs).
MAX_IMAGE_PIXELS = 40_000_000


@dataclass(frozen=True)
class FileKind:
    type: str  # what goes in candidates.resume_file_type
    extension: str
    content_type: str


KINDS = {
    "pdf": FileKind("pdf", "pdf", "application/pdf"),
    "doc": FileKind("doc", "doc", "application/msword"),
    "docx": FileKind("docx", "docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    "jpg": FileKind("jpg", "jpg", "image/jpeg"),
    "png": FileKind("png", "png", "image/png"),
}
EXTENSIONS = {"pdf": "pdf", "doc": "doc", "docx": "docx", "jpg": "jpg", "jpeg": "jpg", "png": "png"}
IMAGE_TYPES = {"jpg", "png"}

OLE_SIGNATURE = bytes.fromhex("D0CF11E0A1B11AE1")
# Directory entry names in OLE files are UTF-16LE; Word 97-2003 documents have a "WordDocument" stream.
WORD_STREAM = "WordDocument".encode("utf-16-le")


class InvalidResumeFile(Exception):
    pass


def kind_for_file_name(file_name: str) -> FileKind | None:
    """The type the file name claims (used only to sign the upload). None if the extension is not accepted."""
    _, dot, extension = file_name.rpartition(".")
    if not dot:
        return None
    key = EXTENSIONS.get(extension.strip().lower())
    return KINDS[key] if key else None


def _is_docx(data: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = set(archive.namelist())  # reads only the central directory, nothing is decompressed
    except (zipfile.BadZipFile, ValueError):
        return False
    return "[Content_Types].xml" in names and "word/document.xml" in names


def detect_kind(data: bytes) -> FileKind | None:
    """The real type of the file, from its bytes. None if it is none of the accepted types."""
    if not data:
        return None
    if data.startswith(b"PK\x03\x04"):
        return KINDS["docx"] if _is_docx(data) else None
    if data.startswith(OLE_SIGNATURE):
        return KINDS["doc"] if WORD_STREAM in data else None
    if data.startswith(b"\xff\xd8\xff"):
        return KINDS["jpg"]
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return KINDS["png"]
    # PDF readers accept the header anywhere in the first 1 KB (some generators put bytes before it).
    if b"%PDF-" in data[:1024]:
        return KINDS["pdf"]
    return None


def strip_image_metadata(data: bytes, kind: FileKind) -> bytes:
    """Re-encodes a photo without EXIF (camera, date, GPS location) or text chunks, keeping it upright."""
    import warnings

    from PIL import Image, ImageOps

    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    try:
        # Pillow only warns between the limit and twice the limit; refuse there too.
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            image = Image.open(io.BytesIO(data))
        with image:
            image.load()
            upright = ImageOps.exif_transpose(image)  # applies the EXIF rotation before the EXIF is dropped
            output = io.BytesIO()
            if kind.type == "jpg":
                if upright.mode not in ("RGB", "L"):
                    upright = upright.convert("RGB")
                upright.save(output, format="JPEG", quality=90, optimize=True)
            else:
                upright.save(output, format="PNG", optimize=True)
    except (OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
        raise InvalidResumeFile(str(error)) from error
    return output.getvalue()


def safe_file_name(file_name: str, kind: FileKind) -> str:
    """A tidy name for display and download: no path, no control characters, at most 120 characters, and the
    extension of the real type ("cv.doc" that is really a PDF becomes "cv.pdf")."""
    name = file_name.replace("\\", "/").rsplit("/", 1)[-1]
    name = unicodedata.normalize("NFC", name)
    name = "".join(char for char in name if unicodedata.category(char)[0] != "C")
    stem, dot, extension = name.rpartition(".")
    if not dot or extension.lower() not in EXTENSIONS:
        stem = name
    stem = re.sub(r"\s+", " ", stem).strip(" .") or "curriculo"
    return f"{stem[:120]}.{kind.extension}"
