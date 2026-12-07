"""PDF -> clean text, with OCR fallback for scanned documents.

Text layer via pypdf. Pages with almost no extractable text are treated as
scans and sent to Tesseract (lang "ind") when pytesseract and the Tesseract
binary are installed; otherwise the document is flagged `needs_ocr` so it shows
up in the work queue instead of silently producing an empty article list.
"""
import hashlib
import os
import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from pypdf import PdfReader

HERE = Path(__file__).parent
CACHE = HERE / "cache" / "pdf"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"

NOISE = [
    re.compile(r"^\s*-\s*\d+\s*-\s*$"),                      # "- 3 -"
    re.compile(r"^\s*\d+\s*/\s*\d+\s*$"),                    # "3 / 60"
    re.compile(r"^\s*(www\.)?(peraturan|jdih)[\w.]*\.go\.id\S*\s*$", re.I),
    re.compile(r"^\s*(jdih\.)?[\w.-]+\.go\.id\s*$", re.I),
    re.compile(r"^\s*PRESIDEN\s*$|^\s*REPUBLIK INDONESIA\s*$"),  # running header on PP/Perpres pages
    re.compile(r"^\s*SK No\s*\d+\s*[A-Z]?\s*$"),             # Setneg sheet numbers
]


def download(url):
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / (hashlib.sha1(url.encode()).hexdigest()[:16] + ".pdf")
    if not path.exists() or path.stat().st_size < 1000:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=120)
        r.raise_for_status()
        path.write_bytes(r.content)
    return path


# Bumped when OCR output improves, so cached texts that needed OCR are redone once.
# 2: rotated scans are turned upright first.
OCR_VERSION = "tesseract-ind-2"
# Articles sit in the body; the hundreds of scanned annex pages that follow (tables, forms) are not
# worth hours of OCR every time a new document arrives.
OCR_MAX_PAGES = 150
TESSERACT_WIN = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
# The Windows installer ships only eng, so ind.traineddata sits in a user-writable folder. Not under
# AppData: the Microsoft Store Python (and every process it starts) gets a private view of AppData.
USER_TESSDATA = Path(os.environ.get("TESSDATA_DIR") or Path.home() / "tessdata")


def _tesseract():
    """pytesseract ready to read Indonesian, or None when OCR cannot run here."""
    try:
        import pytesseract
    except ImportError:
        return None
    if not shutil.which("tesseract"):
        if not TESSERACT_WIN.exists():
            return None
        pytesseract.pytesseract.tesseract_cmd = str(TESSERACT_WIN)
    if (USER_TESSDATA / "ind.traineddata").exists():
        # Via the environment: pytesseract on Windows passes a quoted --tessdata-dir on verbatim.
        os.environ["TESSDATA_PREFIX"] = str(USER_TESSDATA)
        return pytesseract
    try:
        return pytesseract if "ind" in pytesseract.get_languages(config="") else None
    except Exception:
        return None


def ocr_available():
    return _tesseract() is not None


def _page_image(pdf_path, page, index):
    """The page rendered by PyMuPDF when it loads, else the scan image embedded in the page
    (Windows Smart App Control on the owner's PC blocks PyMuPDF's unsigned DLL)."""
    try:
        import fitz  # PyMuPDF
        from PIL import Image
        pix = fitz.open(pdf_path)[index].get_pixmap(dpi=300)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    except Exception:
        pass
    try:
        images = list(page.images)
        if not images:
            return None
        img = max(images, key=lambda im: len(im.data)).image
    except Exception:  # JBIG2 and other filters pypdf cannot decode
        return None
    img = img.convert("L")
    if img.width < 1500:  # low-resolution scans: Tesseract reads small glyphs badly
        img = img.resize((img.width * 2, img.height * 2))
    return img


COMMON = re.compile(r"\b(?:dan|yang|di|dengan|untuk|pada|dalam|atau|tidak|ini|Pasal|ayat|Peraturan)\b", re.I)


def _reads_as_text(s):
    words = re.findall(r"[A-Za-z]{2,}", s or "")
    return len(words) < 20 or len(COMMON.findall(s)) >= 0.04 * len(words)


def _ocr_image(img):
    tess = _tesseract()
    if not tess or img is None:
        return None
    try:
        out = tess.image_to_string(img, lang="ind")
        if _reads_as_text(out):
            return out
        # Sideways or upside-down scans come out as gibberish: let Tesseract find the orientation.
        rot = int(re.search(r"Rotate:\s*(\d+)", tess.image_to_osd(img, config="--psm 0")).group(1))
        for angle in dict.fromkeys([-rot, rot]) if rot else []:
            again = tess.image_to_string(img.rotate(angle, expand=True), lang="ind")
            if len(COMMON.findall(again)) > len(COMMON.findall(out)):
                out = again
        return out
    except Exception:
        return None


def extract(pdf_path):
    reader = PdfReader(str(pdf_path))
    pages = [page.extract_text() or "" for page in reader.pages]
    scanned = [i for i, t in enumerate(pages) if len(t.strip()) < 80]
    todo, skipped = scanned[:OCR_MAX_PAGES], len(scanned[OCR_MAX_PAGES:])
    ocr_pages = 0
    if todo and ocr_available():
        # Each OCR call runs tesseract.exe in its own process, so threads give real parallelism.
        # Images are decoded here in small batches: pypdf shares one file stream, and a whole
        # document's worth of 300-dpi pages would not fit in memory.
        os.environ.setdefault("OMP_THREAD_LIMIT", "1")
        workers = max(1, min(6, (os.cpu_count() or 2) - 1))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for k in range(0, len(todo), workers):
                batch = todo[k:k + workers]
                imgs = [_page_image(pdf_path, reader.pages[i], i) for i in batch]
                for i, o in zip(batch, pool.map(_ocr_image, imgs)):
                    if o and len(o.strip()) >= 80:
                        pages[i], ocr_pages = o, ocr_pages + 1
    failed = len(todo) - ocr_pages
    text = clean("\n".join(pages))
    return {
        "text": text,
        "pages": len(pages),
        "ocr_pages": ocr_pages,
        "ocr_skipped": skipped,
        "ocr": OCR_VERSION if ocr_available() else None,
        "needs_ocr": failed > max(1, (len(pages) - skipped) // 4),
        "sha1": hashlib.sha1(text.encode()).hexdigest(),
    }


def clean(text):
    lines = []
    for line in text.replace("\r", "").split("\n"):
        if any(rx.match(line) for rx in NOISE):
            continue
        line = re.sub(r"[ \t]+", " ", line).strip()
        # OCR-layer artefacts on scanned copies: "Pasal6", "Pasa!I", "Pa sal 12"
        line = re.sub(r"^Pa\s?sa\s?[l!1I|]\s*(\d+[A-Z]?|[IVX]+)$", r"Pasal \1", line)
        line = re.sub(r"^BAB\s*([IVXL]+)$", r"BAB \1", line)
        line = line.replace("MENTER!", "MENTERI")
        lines.append(line)
    t = "\n".join(lines)
    t = re.sub(r"(\w)-\n(\w)", r"\1\2", t)          # hyphenated line breaks
    t = re.sub(r"dan/\s*a\s*tau", "dan/atau", t)       # frequent pypdf artefact
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()
