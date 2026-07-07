"""CV file → text extraction.

Supported formats: .pdf, .docx, .txt, .md. Like the embedding layer,
parser imports are lazy so importing the app stays cheap and tests that
don't touch a given format don't need its parser loaded.

Limitation (documented in the README): scanned/image-only PDFs have no
text layer, so extraction yields nothing — proper support would need an
OCR step (e.g. tesseract), which is out of scope for the prototype. The
API surfaces this case as a clear 422 instead of silently storing an
empty profile.
"""

from pathlib import Path

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}


class UnsupportedFileType(Exception):
    """The file extension is not one we can extract text from."""


class ExtractionFailed(Exception):
    """The file could not be parsed (corrupt/invalid)."""


def extract_text(filename: str, data: bytes) -> str:
    """Return the plain text contained in an uploaded CV file.

    Raises UnsupportedFileType for unknown extensions and ExtractionFailed
    when the file cannot be parsed. May return an empty string (e.g. a
    scanned PDF) — the caller decides how to handle that.
    """
    extension = Path(filename or "").suffix.lower()

    if extension in {".txt", ".md"}:
        return data.decode("utf-8", errors="replace").strip()

    if extension == ".pdf":
        return _extract_pdf(data)

    if extension == ".docx":
        return _extract_docx(data)

    raise UnsupportedFileType(
        f"Unsupported file type '{extension or 'none'}'. "
        f"Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
    )


def _extract_pdf(data: bytes) -> str:
    import io

    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [page.extract_text() or "" for page in reader.pages]
    except PdfReadError as error:
        raise ExtractionFailed(f"Could not read PDF: {error}") from error
    return "\n".join(pages).strip()


def _extract_docx(data: bytes) -> str:
    import io
    import zipfile

    from docx import Document
    from docx.opc.exceptions import PackageNotFoundError

    try:
        document = Document(io.BytesIO(data))
    except (PackageNotFoundError, zipfile.BadZipFile, KeyError, ValueError) as error:
        # A .docx is a zip archive; corrupt files surface as BadZipFile.
        raise ExtractionFailed(f"Could not read DOCX: {error}") from error

    parts = [paragraph.text for paragraph in document.paragraphs]
    # Tables are common in CV layouts (skills grids, work history).
    for table in document.tables:
        for row in table.rows:
            parts.extend(cell.text for cell in row.cells)
    return "\n".join(part for part in parts if part.strip()).strip()
