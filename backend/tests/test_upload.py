"""Tests for the CV upload endpoint.

Real files are generated in-memory: DOCX via python-docx (a writer as
well as a reader) and PDF as a minimal hand-built document with one text
object — enough for pypdf to extract text from, with no extra test
dependencies.
"""

import io

from docx import Document


def _docx_bytes(*paragraphs: str) -> bytes:
    document = Document()
    for paragraph in paragraphs:
        document.add_paragraph(paragraph)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _pdf_bytes(text: str) -> bytes:
    """Build a minimal single-page PDF containing `text`."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % number)
        out.write(body)
        out.write(b"\nendobj\n")
    xref_position = out.tell()
    out.write(b"xref\n0 %d\n" % (len(objects) + 1))
    out.write(b"0000000000 65535 f \n")
    for offset in offsets:
        out.write(b"%010d 00000 n \n" % offset)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\n" % (len(objects) + 1))
    out.write(b"startxref\n%d\n%%%%EOF\n" % xref_position)
    return out.getvalue()


def upload(client, name, filename, content, content_type="application/octet-stream"):
    return client.post(
        "/api/candidates/upload",
        data={"name": name},
        files={"file": (filename, content, content_type)},
    )


# --- happy paths ---------------------------------------------------------------


def test_upload_txt_cv(client):
    response = upload(client, "Ana", "cv.txt", b"python fastapi developer, 6 years")
    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Ana"
    assert "python fastapi" in body["profile_text"]


def test_upload_docx_cv(client):
    content = _docx_bytes("Senior Python developer.", "Stack: fastapi, sql.")
    response = upload(client, "Boris", "cv.docx", content)
    assert response.status_code == 201
    assert "fastapi" in response.json()["profile_text"]


def test_upload_pdf_cv(client):
    response = upload(client, "Vera", "cv.pdf", _pdf_bytes("python fastapi expert"))
    assert response.status_code == 201
    assert "python fastapi" in response.json()["profile_text"]


def test_uploaded_candidate_is_ranked(client):
    job = client.post(
        "/api/jobs", json={"title": "Python Dev", "description": "python fastapi"}
    ).json()
    upload(client, "FileFani", "cv.txt", b"python fastapi python")
    client.post("/api/candidates", json={"name": "ReactRadi", "profile_text": "react"})

    matches = client.get(f"/api/jobs/{job['id']}/matches").json()["matches"]
    assert [m["candidate"]["name"] for m in matches] == ["FileFani", "ReactRadi"]


# --- error paths -----------------------------------------------------------------


def test_unsupported_extension_is_rejected(client):
    response = upload(client, "Zara", "cv.exe", b"whatever")
    assert response.status_code == 415
    assert "Unsupported" in response.json()["detail"]


def test_file_with_no_text_is_rejected(client):
    response = upload(client, "Empty", "cv.txt", b"   \n  ")
    assert response.status_code == 422
    assert "No text" in response.json()["detail"]


def test_corrupt_docx_is_rejected(client):
    response = upload(client, "Corrupt", "cv.docx", b"this is not a zip archive")
    assert response.status_code == 422


def test_oversized_file_is_rejected(client):
    response = upload(client, "Big", "cv.txt", b"x" * (5 * 1024 * 1024 + 1))
    assert response.status_code == 413


def test_empty_name_is_rejected(client):
    response = upload(client, "", "cv.txt", b"python developer")
    assert response.status_code == 422
