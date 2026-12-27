from typing import Tuple
from fastapi import UploadFile
import json
from pathlib import Path


class UnsupportedFileType(ValueError):
    """The file extension is not one that can be read."""


async def read_file_to_text(file: UploadFile) -> Tuple[str, str]:
    """
    Reads an UploadFile and returns its content as a single text blob,
    along with a source_type string ("pdf", "md", "json").
    """
    filename = file.filename
    ext = Path(filename).suffix.lower()

    content = await file.read()

    if ext == ".pdf":
        import fitz  # PyMuPDF
        doc = fitz.open(stream=content, filetype="pdf")
        pages = [page.get_text() for page in doc]
        text = "\n\n".join(pages)
        return text, "pdf"

    elif ext == ".md":
        return content.decode("utf-8"), "md"

    elif ext == ".txt":
        return content.decode("utf-8"), "text"


    elif ext == ".json":
        try:
            data = json.loads(content)
            flat_text = json.dumps(data, indent=2)
            return flat_text, "json"
        except Exception as e:
            raise ValueError(f"Failed to parse JSON: {e}")

    else:
        raise UnsupportedFileType(f"Unsupported file type: {ext}")
