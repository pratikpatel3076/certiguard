"""Extract text from a certificate (image or PDF) with OpenCV + Tesseract."""
import os
from pathlib import Path

import cv2
import numpy as np
import pytesseract
from PIL import Image

from app import config

pytesseract.pytesseract.tesseract_cmd = config.TESSERACT_CMD
# One thread per Tesseract process: its multi-threading slows down small
# images, and memo cell re-reads already run several processes side by side.
os.environ.setdefault("OMP_THREAD_LIMIT", "1")

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}
SUPPORTED_EXTENSIONS = IMAGE_EXTENSIONS | {".pdf"}


class OCRError(Exception):
    """The file could not be read or OCR could not run."""


def _load_pdf_first_page(path):
    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(str(path))
    except Exception as e:
        raise OCRError("The PDF could not be opened (corrupt or password-protected).") from e
    try:
        if len(pdf) == 0:
            raise OCRError("The PDF has no pages.")
        page = pdf[0]
        bitmap = page.render(scale=config.PDF_RENDER_DPI / 72)
        rgb = np.array(bitmap.to_pil().convert("RGB"))
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    finally:
        pdf.close()


def load_image(file_path):
    """Return the certificate as an OpenCV BGR image (first page for PDFs)."""
    path = Path(file_path)
    if not path.is_file():
        raise OCRError(f"File not found: {path}")
    if path.stat().st_size == 0:
        raise OCRError("The file is empty.")
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise OCRError(f"Unsupported file type '{suffix}'. Use PNG, JPG or PDF.")
    if suffix == ".pdf":
        return _load_pdf_first_page(path)

    # np.fromfile + imdecode works with non-English characters in the path,
    # unlike cv2.imread on Windows.
    data = np.fromfile(str(path), dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        raise OCRError("The image could not be decoded (the file may be corrupt).")
    return image


def extract_text(file_path):
    image = load_image(file_path)

    return text_from_image(image)


def deskew(image):
    """Straighten a slightly tilted page (up to 10 degrees).

    The angle comes from the smallest rectangle around all the ink, which on a
    bordered document is the border itself. Block OCR (psm 6) needs straight
    lines: even a 1-degree tilt runs neighbouring table rows together."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    _, ink = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    pts = cv2.findNonZero(ink)
    if pts is None:
        return image
    angle = cv2.minAreaRect(pts)[-1]
    while angle <= -45:         # OpenCV versions report (-90, 0] or (0, 90]
        angle += 90
    while angle > 45:
        angle -= 90
    if abs(angle) < 0.05 or abs(angle) > 10:
        return image
    h, w = image.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(image, m, (w, h), flags=cv2.INTER_CUBIC,
                          borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255))


def binarize(image):
    """Grayscale, light blur (noise removal), Otsu threshold."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return thresh


OCR_MAX_WIDTH = 2000   # very large pages (300-DPI PDFs) read worse: small marks blur together


def text_from_image(image, psm=None):
    """OCR an OpenCV BGR image (lets callers reuse one decoded image).
    psm=6 ("one uniform block") keeps table rows on one line: used for memos."""
    h, w = image.shape[:2]
    if w > OCR_MAX_WIDTH:
        scale = OCR_MAX_WIDTH / w
        image = cv2.resize(image, (OCR_MAX_WIDTH, int(h * scale)), interpolation=cv2.INTER_AREA)

    thresh = binarize(image)

    try:
        return pytesseract.image_to_string(Image.fromarray(thresh),
                                           config=f"--psm {psm}" if psm else "")
    except pytesseract.TesseractNotFoundError as e:
        raise OCRError(
            "Tesseract OCR is not installed or not found. Install it or set "
            "CERTIGUARD_TESSERACT_CMD.") from e
