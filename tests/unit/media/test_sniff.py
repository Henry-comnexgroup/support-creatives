import struct

import pytest

from app.modules.media import sniff
from app.modules.media.sniff import detect, previewable


def ftyp(major: bytes, *compatible: bytes) -> bytes:
    body = major + b"\x00\x00\x02\x00" + b"".join(compatible)
    return struct.pack(">I", 8 + len(body)) + b"ftyp" + body + b"\x00\x00\x00\x08free"


def ebml(doctype: bytes) -> bytes:
    fields = (
        b"\x42\x86\x81\x01"  # EBMLVersion 1
        + b"\x42\xf7\x81\x01"  # EBMLReadVersion 1
        + b"\x42\xf2\x81\x04"
        + b"\x42\xf3\x81\x08"
        + b"\x42\x82"
        + bytes([0x80 | len(doctype)])
        + doctype
    )
    return b"\x1a\x45\xdf\xa3" + bytes([0x80 | len(fields)]) + fields + b"\x18\x53\x80\x67"


def bmp(dib_size: int = 40) -> bytes:
    return b"BM" + struct.pack("<IHHI", 1000, 0, 0, 54) + struct.pack("<I", dib_size) + b"\x00" * 40


def ts(packet: int = 188, prefix: int = 0) -> bytes:
    out = b""
    for _ in range(3):
        out += b"\x00" * prefix + b"\x47" + b"\x1f\xff\x10" + b"\xff" * (packet - prefix - 4)
    return out


HEADS = {
    "jpeg": (b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"\x00" * 20, "image"),
    "png": (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + b"\x00" * 20, "image"),
    "gif": (b"GIF89a\x01\x00\x01\x00" + b"\x00" * 20, "image"),
    "webp": (b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 20, "image"),
    "bmp": (bmp(), "image"),
    "tiff": (b"II*\x00\x08\x00\x00\x00" + b"\x00" * 20, "image"),
    "heic": (ftyp(b"heic", b"mif1", b"heic"), "image"),
    "avif": (ftyp(b"avif", b"avif", b"mif1", b"miaf"), "image"),
    "mp4": (ftyp(b"isom", b"isom", b"iso2", b"avc1", b"mp41"), "video"),
    "mov": (ftyp(b"qt  ", b"qt  "), "video"),
    "3gp": (ftyp(b"3gp5", b"3gp5", b"isom"), "video"),
    "webm": (ebml(b"webm"), "video"),
    "mkv": (ebml(b"matroska"), "video"),
    "avi": (b"RIFF\x24\x00\x00\x00AVI LIST" + b"\x00" * 20, "video"),
    "wmv": (
        bytes.fromhex("3026b2758e66cf11a6d900aa0062ce6c") + b"\x00" * 20,
        "video",
    ),
    "flv": (b"FLV\x01\x05\x00\x00\x00\x09" + b"\x00" * 20, "video"),
    "mpeg": (b"\x00\x00\x01\xba\x44\x00\x04\x00" + b"\x00" * 20, "video"),
}


@pytest.mark.parametrize("fmt", sorted(HEADS))
def test_every_accepted_format_is_recognised_from_its_first_bytes(fmt: str) -> None:
    head, kind = HEADS[fmt]

    found = detect(head)

    assert found is not None
    assert (found.format, found.kind) == (fmt, kind)
    assert found.mime == sniff.MIME[fmt]


@pytest.mark.parametrize(
    ("head", "fmt"),
    [
        (b"MM\x00*\x00\x00\x00\x08" + b"\x00" * 20, "tiff"),
        (b"GIF87a" + b"\x00" * 20, "gif"),
        (ftyp(b"mif1", b"mif1", b"heic"), "heic"),
        (ftyp(b"mif1", b"mif1", b"avif"), "avif"),
        (ftyp(b"heix", b"mif1"), "heic"),
        (ftyp(b"mp42", b"mp42", b"isom"), "mp4"),
        (ftyp(b"M4V ", b"M4V ", b"M4A ", b"mp42"), "mp4"),
        (ftyp(b"avc1"), "mp4"),
        (ftyp(b"3g2a"), "3gp"),
        (ts(), "mpeg"),
        (ts(192, 4), "mpeg"),
        (bmp(124), "bmp"),
    ],
)
def test_variants_of_the_same_container_get_the_right_format(head: bytes, fmt: str) -> None:
    found = detect(head)

    assert found is not None
    assert found.format == fmt


@pytest.mark.parametrize(
    "head",
    [
        pytest.param(b"", id="empty"),
        pytest.param(b"\xff\xd8", id="shorter-than-jpeg-magic"),
        pytest.param(b'<svg xmlns="http://www.w3.org/2000/svg"></svg>', id="svg"),
        pytest.param(b'<?xml version="1.0"?><svg></svg>', id="svg-with-xml-header"),
        pytest.param(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n", id="pdf"),
        pytest.param(b"PK\x03\x04\x14\x00\x00\x00", id="zip"),
        pytest.param("Xin chào, đây là văn bản".encode(), id="text"),
        pytest.param(b"# Checklist video\n\n- item", id="markdown"),
        pytest.param(b"BM this is a text that starts with BM", id="text-starting-with-BM"),
        pytest.param(b"RIFF\x24\x00\x00\x00WAVEfmt ", id="wav-audio"),
        pytest.param(ftyp(b"M4A ", b"M4A ", b"mp42", b"isom"), id="m4a-audio"),
        pytest.param(ftyp(b"crx ", b"crx "), id="canon-raw"),
        pytest.param(ebml(b"other"), id="ebml-unknown-doctype"),
        pytest.param(b"FLV\x01\x04\x00\x00\x00\x09", id="flv-audio-only"),
        pytest.param(b"\x47" + b"\x00" * 400, id="single-ts-sync-byte"),
        pytest.param(b"ID3\x04\x00\x00\x00\x00\x00\x00", id="mp3"),
    ],
)
def test_anything_that_is_not_an_image_or_a_video_is_refused(head: bytes) -> None:
    assert detect(head) is None


@pytest.mark.parametrize("head", [ts(), ts(192, 4), *(head for head, _ in HEADS.values())])
def test_the_first_head_bytes_are_enough_for_every_signature(head: bytes) -> None:
    assert detect(head[: sniff.HEAD_BYTES]) == detect(head)
    assert detect(head) is not None


@pytest.mark.parametrize(
    ("fmt", "expected"),
    [
        ("jpeg", True),
        ("png", True),
        ("gif", True),
        ("webp", True),
        ("bmp", True),
        ("avif", True),
        ("mp4", True),
        ("webm", True),
        ("mov", True),
        ("heic", False),
        ("tiff", False),
        ("mkv", False),
        ("avi", False),
        ("wmv", False),
        ("flv", False),
        ("3gp", False),
        ("mpeg", False),
    ],
)
def test_previewable_formats_match_what_browsers_show(fmt: str, expected: bool) -> None:
    assert previewable(fmt) is expected


def test_every_format_has_a_mime_and_an_extension() -> None:
    assert set(sniff.MIME) == set(sniff.EXTENSION) == set(HEADS)
