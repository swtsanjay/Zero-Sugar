import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TypedDict

from pypdf import PdfReader


class ExtractedPage(TypedDict):
    page: int
    text: str
    used_ocr: bool


def ocr_page(pdf_path: Path, page_number: int, image_prefix: Path) -> str:
    subprocess.run(
        [
            "pdftoppm",
            "-f", str(page_number),
            "-l", str(page_number),
            "-scale-to", "2400",
            "-png",
            "-singlefile",
            str(pdf_path),
            str(image_prefix),
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )

    result = subprocess.run(
        [
            "tesseract",
            str(image_prefix.with_suffix(".png")),
            "stdout",
            "-l", "eng+hin",
        ],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    return result.stdout.strip()


def extract_pdf_pages(pdf_path: Path) -> list[ExtractedPage]:
    pdf_path = pdf_path.resolve()
    reader = PdfReader(pdf_path)

    if reader.is_encrypted:
        raise ValueError("Password-protected PDFs are not supported.")

    pages: list[ExtractedPage] = []
    with TemporaryDirectory(prefix="zero-sugar-pdf-") as directory:
        image_prefix = Path(directory) / "page"

        for page_number, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            used_ocr = not text
            if used_ocr:
                text = ocr_page(pdf_path, page_number, image_prefix)

            pages.append({
                "page": page_number,
                "text": text,
                "used_ocr": used_ocr,
            })

    return pages