from io import BytesIO

import fitz  # PyMuPDF
import pytest
from fastapi import UploadFile

from vector_backend.utils.parsers import UnsupportedFileType, read_file_to_text


async def read(filename: str, content: bytes):
    """Helper: read an uploaded file with this name and content."""
    return await read_file_to_text(UploadFile(filename=filename, file=BytesIO(content)))


@pytest.mark.asyncio
async def test_text_formats():
    assert await read("a.MD", "# Γειά\nHello".encode()) == ("# Γειά\nHello", "md")
    assert await read("a.txt", b"plain") == ("plain", "text")
    assert await read("a.json", b'{"key":"value"}') == ('{\n  "key": "value"\n}', "json")


@pytest.mark.asyncio
async def test_pdf_pages_are_read_in_order():
    document = fitz.open()
    for text in ("First page", "Second page"):
        document.new_page().insert_text((72, 72), text)
    text, source_type = await read("a.pdf", document.tobytes())
    assert source_type == "pdf"
    assert [line for line in text.splitlines() if line] == ["First page", "Second page"]


@pytest.mark.asyncio
async def test_unsupported_type():
    with pytest.raises(UnsupportedFileType, match=".exe"):
        await read("a.exe", b"x")
