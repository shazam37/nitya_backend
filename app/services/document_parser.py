"""
Extract text from uploaded documents (PDF, images).
Text is passed to the agent for analysis — never stored server-side.
"""
import io
import base64
from typing import Optional


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extract all text from a PDF using pdfplumber."""
    import pdfplumber
    text_parts = []
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                text_parts.append(text)
    return "\n\n".join(text_parts)


def extract_text_from_image(file_bytes: bytes, mime_type: str = "image/jpeg") -> Optional[str]:
    """
    For image-based documents (e.g. photo of payslip), we pass the image directly
    to Claude's vision capability instead of extracting text here.
    Returns None to signal that the caller should use vision mode.
    """
    return None  # Handled by agent sending image bytes to Claude


def get_document_text(file_bytes: bytes, content_type: str) -> tuple[str | None, str | None]:
    """
    Returns (extracted_text, base64_image).
    For PDFs: returns (text, None).
    For images: returns (None, base64_string) — caller sends to Claude vision.
    """
    if content_type == "application/pdf":
        try:
            text = extract_text_from_pdf(file_bytes)
            return text, None
        except Exception as e:
            raise ValueError(f"Could not parse PDF: {e}")

    elif content_type.startswith("image/"):
        b64 = base64.standard_b64encode(file_bytes).decode("utf-8")
        return None, b64

    else:
        raise ValueError(f"Unsupported file type: {content_type}. Supported: PDF, JPEG, PNG, WEBP.")
