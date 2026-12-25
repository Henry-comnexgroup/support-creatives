"""Tell images and videos apart from everything else by their first bytes.

The browser's file name and Content-Type are never trusted: a renamed text file stays a text file.
SVG is refused on purpose (it is XML that can run scripts). Signatures are data, not `if` chains;
the containers that share a header (`ftyp`, RIFF, EBML) are told apart by the bytes after it.
"""

import struct
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

Kind = Literal["image", "video"]

# MPEG-TS from camcorders (.m2ts) puts its third sync byte at 4 + 2 * 192 = 388.
HEAD_BYTES = 512

MIME: dict[str, str] = {
    "jpeg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
    "bmp": "image/bmp",
    "tiff": "image/tiff",
    "heic": "image/heic",
    "avif": "image/avif",
    "mp4": "video/mp4",
    "mov": "video/quicktime",
    "webm": "video/webm",
    "mkv": "video/x-matroska",
    "avi": "video/x-msvideo",
    "wmv": "video/x-ms-wmv",
    "flv": "video/x-flv",
    "3gp": "video/3gpp",
    "mpeg": "video/mpeg",
}

EXTENSION: dict[str, str] = {
    "jpeg": "jpg",
    "png": "png",
    "gif": "gif",
    "webp": "webp",
    "bmp": "bmp",
    "tiff": "tiff",
    "heic": "heic",
    "avif": "avif",
    "mp4": "mp4",
    "mov": "mov",
    "webm": "webm",
    "mkv": "mkv",
    "avi": "avi",
    "wmv": "wmv",
    "flv": "flv",
    "3gp": "3gp",
    "mpeg": "mpg",
}

# What Chrome and Firefox show without plug-ins (MOV only when its codec is H.264).
PREVIEWABLE = frozenset({"jpeg", "png", "gif", "webp", "bmp", "avif", "mp4", "webm", "mov"})


@dataclass(frozen=True, slots=True)
class Detected:
    format: str
    kind: Kind
    mime: str


def _bmp_header(head: bytes) -> bool:
    """ "BM" alone is two letters; the DIB header size that follows has only a few legal values."""
    if len(head) < 18:
        return False
    (dib_size,) = struct.unpack_from("<I", head, 14)
    return dib_size in {12, 40, 52, 56, 64, 108, 124}


def _flv_has_video(head: bytes) -> bool:
    return len(head) > 4 and bool(head[4] & 0x01)


@dataclass(frozen=True, slots=True)
class Signature:
    format: str
    kind: Kind
    offset: int
    magic: bytes
    then: tuple[tuple[int, bytes], ...] = ()
    check: Callable[[bytes], bool] | None = None

    def matches(self, head: bytes) -> bool:
        for offset, magic in ((self.offset, self.magic), *self.then):
            if head[offset : offset + len(magic)] != magic:
                return False
        return self.check is None or self.check(head)


SIGNATURES: tuple[Signature, ...] = (
    Signature("jpeg", "image", offset=0, magic=b"\xff\xd8\xff"),
    Signature("png", "image", offset=0, magic=b"\x89PNG\r\n\x1a\n"),
    Signature("gif", "image", offset=0, magic=b"GIF87a"),
    Signature("gif", "image", offset=0, magic=b"GIF89a"),
    Signature("webp", "image", offset=0, magic=b"RIFF", then=((8, b"WEBP"),)),
    Signature("bmp", "image", offset=0, magic=b"BM", check=_bmp_header),
    Signature("tiff", "image", offset=0, magic=b"II*\x00"),
    Signature("tiff", "image", offset=0, magic=b"MM\x00*"),
    Signature("avi", "video", offset=0, magic=b"RIFF", then=((8, b"AVI "),)),
    Signature("wmv", "video", offset=0, magic=bytes.fromhex("3026b2758e66cf11a6d900aa0062ce6c")),
    Signature("flv", "video", offset=0, magic=b"FLV\x01", check=_flv_has_video),
    Signature("mpeg", "video", offset=0, magic=b"\x00\x00\x01\xba"),
    Signature("mpeg", "video", offset=0, magic=b"\x47", then=((188, b"\x47"), (376, b"\x47"))),
    Signature("mpeg", "video", offset=4, magic=b"\x47", then=((196, b"\x47"), (388, b"\x47"))),
)

# ISO base media (`ftyp` box): the brands decide what is inside.
AVIF_BRANDS = frozenset({b"avif", b"avis"})
HEIF_GENERIC_BRANDS = frozenset({b"mif1", b"msf1"})  # any HEIF; AVIF also lists them
HEIC_BRANDS = frozenset({b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx"})
AUDIO_BRANDS = frozenset({b"M4A ", b"M4B ", b"M4P ", b"F4A ", b"F4B "})
VIDEO_BRAND_PREFIXES = (
    b"iso",
    b"mp4",
    b"mp7",
    b"avc",
    b"M4V",
    b"dash",
    b"XAVC",
    b"MSNV",
    b"f4v",
    b"mmp4",
    b"nd",
)

# EBML (Matroska family): the DocType element says WebM or Matroska.
EBML_MAGIC = b"\x1a\x45\xdf\xa3"
EBML_DOCTYPE_ID = b"\x42\x82"
EBML_DOCTYPES = {b"webm": "webm", b"matroska": "mkv"}


def _ftyp(head: bytes) -> str | None:
    if head[4:8] != b"ftyp" or len(head) < 12:
        return None
    (size,) = struct.unpack_from(">I", head, 0)
    end = min(max(size, 16), len(head))
    major = head[8:12]
    compatible = {head[i : i + 4] for i in range(16, end - 3, 4)}
    brands = {major} | compatible
    if brands & AVIF_BRANDS:
        return "avif"
    if major in HEIF_GENERIC_BRANDS or brands & HEIC_BRANDS:
        return "heic"
    if major == b"qt  ":
        return "mov"
    if major.startswith((b"3gp", b"3g2")):
        return "3gp"
    if major in AUDIO_BRANDS:
        return None
    if any(brand.startswith(VIDEO_BRAND_PREFIXES) for brand in brands):
        return "mp4"
    return None


def _ebml(head: bytes) -> str | None:
    if not head.startswith(EBML_MAGIC):
        return None
    at = head.find(EBML_DOCTYPE_ID, len(EBML_MAGIC))
    if at < 0 or at + 3 > len(head):
        return None
    size_byte = head[at + 2]
    if not size_byte & 0x80:  # only the one-byte size form is used for a DocType
        return None
    length = size_byte & 0x7F
    return EBML_DOCTYPES.get(head[at + 3 : at + 3 + length])


def _found(fmt: str) -> Detected:
    kind: Kind = "image" if MIME[fmt].startswith("image/") else "video"
    return Detected(fmt, kind, MIME[fmt])


def detect(head: bytes) -> Detected | None:
    """The image or video format of a file from its first `HEAD_BYTES` bytes, or None."""
    for container in (_ftyp, _ebml):
        fmt = container(head)
        if fmt is not None:
            return _found(fmt)
    for signature in SIGNATURES:
        if signature.matches(head):
            return _found(signature.format)
    return None


def previewable(fmt: str) -> bool:
    return fmt in PREVIEWABLE
