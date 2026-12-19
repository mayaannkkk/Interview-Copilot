from io import BytesIO

from pypdf import PdfReader

LIMIT = 5 * 1024 * 1024


def extract_resume_text(data: bytes):
    if len(data) > LIMIT or not data.startswith(b"%PDF-"):
        raise ValueError("Choose a PDF up to 5 MB.")
    try:
        reader = PdfReader(BytesIO(data))
        valid = not reader.is_encrypted and len(reader.pages) <= 10
        text = (
            "\n".join(page.extract_text() or "" for page in reader.pages).strip()
            if valid
            else ""
        )
    except Exception:  # noqa: BLE001 - malformed PDFs raise varied parser errors
        raise ValueError(
            "This PDF could not be read. Export it again or paste your résumé."
        ) from None
    if not valid:
        raise ValueError("Choose an unlocked PDF of up to 10 pages.")
    if not text:
        raise ValueError(
            "No selectable text found. Paste your résumé or use a text-based PDF."
        )
    if len(text) > 24000:
        raise ValueError("Please shorten your résumé to 24,000 characters.")
    return text
