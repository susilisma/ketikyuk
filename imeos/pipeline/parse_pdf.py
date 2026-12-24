"""PDF -> clean text, with OCR fallback for scanned documents.

Text layer via pypdf. Pages with almost no extractable text are treated as
scans and sent to Tesseract (lang "ind") when pytesseract and the Tesseract
binary are installed; otherwise the document is flagged `needs_ocr` so it shows
up in the work queue instead of silently producing an empty article list.
"""
import hashlib
import logging
import math
import os
import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from pypdf import PdfReader

HERE = Path(__file__).parent
CACHE = HERE / "cache" / "pdf"
logging.getLogger("pypdf").setLevel(logging.ERROR)  # a warning per odd font fills the log and slows the run
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"

NOISE = [
    re.compile(r"^\s*-\s*\d+\s*-\s*$"),                      # "- 3 -"
    re.compile(r"^\s*\d+\s*/\s*\d+\s*$"),                    # "3 / 60"
    re.compile(r"^\s*(www\.)?(peraturan|jdih)[\w.]*\.go\.id\S*\s*$", re.I),
    re.compile(r"^\s*(jdih\.)?[\w.-]+\.go\.id\s*$", re.I),
    re.compile(r"^\s*PRESIDEN\s*$|^\s*REPUBLIK INDONESIA\s*$"),  # running header on PP/Perpres pages
    re.compile(r"^\s*SK No\s*\d+\s*[A-Z]?\s*$"),             # Setneg sheet numbers
]


def cached(url):
    return CACHE / (hashlib.sha1(url.encode()).hexdigest()[:16] + ".pdf")


def download(url):
    CACHE.mkdir(parents=True, exist_ok=True)
    path = cached(url)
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


def _stray(s):
    """Share of single letters and undecodable characters among the words: high in a failed OCR, low in a table."""
    words = (s or "").split()
    return sum((len(w) == 1 and not w.isdigit()) or "\ufffd" in w for w in words) / max(1, len(words))


def _failed_layer(page, text):
    """A scan can carry the text layer of an earlier OCR that failed: the page lay sideways, or was a dense table. Its
    scraps pass for text, so the page would never be read again."""
    if len(re.findall(r"[A-Za-z]{2,}", text)) >= 20 and (_reads_as_text(text) or not (page.get("/Rotate") or _stray(text) >= 0.3)):
        return False
    try:  # one image with the page's own proportions fills it; a table drawn as text, with a logo, is left alone
        w, h = float(page.mediabox.width), float(page.mediabox.height)
        xobjects = page["/Resources"]["/XObject"].get_object().values()
        images = [x for x in (x.get_object() for x in xobjects) if x.get("/Subtype") == "/Image" and x.get("/Height")]
        return any(x["/Width"] * x["/Height"] >= 0.8 * w * h and
                   any(0.9 <= x["/Width"] / x["/Height"] / r <= 1.1 for r in (w / h, h / w)) for x in images)
    except Exception:
        return False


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


# Some scans store their text layer from the foot of the page up: article 7, then 6, then the end of 5.
# Bumped when such pages are put in order better, so cached texts that run backwards are read once more.
READER_VERSION = 1
_BODY_END = re.compile(r"(?m)^\s*(?:PENJELASAN\s*$|PENJELASAN\s+ATAS|LAMPIRAN\b)")
_NUMBERED = [(re.compile(r"(?m)^\s*Pasal\s+(\d{1,3})\s*$"), lambda a, b: a - 6 <= b < a),
             (re.compile(r"(?m)^\s*(\d{1,2})\s*\.\s*(?:Ketentuan|Di\s*antara|Pasal\s*\d+\s*di)"), lambda a, b: a - 6 <= b < a),
             (re.compile(r"(?m)^\s*\((\d{1,2})\)\s"), lambda a, b: a > 2 and b == a - 1)]


def countdowns(text):
    """How often an article, amendment item or paragraph of a rule is followed by an earlier one, and out of how many."""
    text = text[max(text.find("MEMUTUSKAN"), 0):]
    end = _BODY_END.search(text, 2000)
    runs = [([int(n) for n in rx.findall(text[:end.start()] if end else text)], back) for rx, back in _NUMBERED]
    return sum(back(a, b) for run, back in runs for a, b in zip(run, run[1:])), sum(max(0, len(r) - 1) for r, _ in runs)


def runs_backwards(text):
    back, steps = countdowns(text)
    return back >= 3 and back > 0.07 * steps  # below that they are references to other articles, alone on a line


def _by_position(page):
    """The page's text from top to bottom and left to right, whichever way the page lies."""
    bits = []

    def visit(text, cm, tm, _font, _size):
        if text.strip():
            a, b = tm[0] * cm[0] + tm[1] * cm[2], tm[0] * cm[1] + tm[1] * cm[3]  # the direction of writing
            x, y = tm[4] * cm[0] + tm[5] * cm[2] + cm[4], tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            n = math.hypot(a, b) or 1
            # a line break after the text only says that a gap follows
            bits.append(((b * x - a * y) / n, (a * x + b * y) / n, len(bits), text.replace("\n", " ")))

    page.extract_text(visitor_text=visit)
    rows = []
    for down, across, i, text in sorted(bits):
        if rows and down - rows[-1][0] <= 4:
            rows[-1][1].append((across, i, text))
        else:
            rows.append((down, [(across, i, text)]))
    out = []
    for _, row in rows:
        row.sort()
        line = "".join((" " if i != before + 1 else "") + text
                       for before, (_, i, text) in zip([row[0][1] - 1] + [r[1] for r in row], row))
        line = re.sub(r"\s+", " ", line).strip()
        out.append(re.sub(r"(?<=\() (?=\w)|(?<=\w) (?=[.,;:)](?:\s|$))", "", line))  # "( 8 ) a . x ;"
    return "\n".join(out)


def extract(pdf_path):
    reader = PdfReader(str(pdf_path))
    pages = [page.extract_text() or "" for page in reader.pages]
    stored = clean("\n".join(pages))
    if runs_backwards(stored):
        turned = [_by_position(page) for page in reader.pages]
        text = clean("\n".join(turned))
        (was, steps), (back, kept) = countdowns(stored), countdowns(text)
        # words that run together ("(1)Barangimpor") would hide the numbers, not put them in order
        if back <= was / 2 and kept >= 0.8 * steps and len(COMMON.findall(text)) >= 0.99 * len(COMMON.findall(stored)):
            pages = turned
    failed_layer = {i for i, t in enumerate(pages) if len(t.strip()) >= 80 and _failed_layer(reader.pages[i], t)}
    scanned = [i for i, t in enumerate(pages) if len(t.strip()) < 80 or i in failed_layer]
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
                    better = (i not in failed_layer or len(COMMON.findall(o or "")) > len(COMMON.findall(pages[i]))
                              or _stray(o) < _stray(pages[i]))
                    if o and len(o.strip()) >= 80 and better:
                        pages[i], ocr_pages = o, ocr_pages + 1
    failed = len(todo) - ocr_pages
    text = clean("\n".join(pages))
    return {
        "text": text,
        "pages": len(pages),
        "ocr_pages": ocr_pages,
        "ocr_skipped": skipped,
        "ocr": OCR_VERSION if ocr_available() else None,
        "reader": READER_VERSION,
        "needs_ocr": failed > max(1, (len(pages) - skipped) // 4),
        "sha1": hashlib.sha1(text.encode()).hexdigest(),
    }


def _pictures(form):
    """The images drawn by a PDF form, also by forms inside it."""
    form = form.get_object()
    inside = (form.get("/Resources") or {}).get("/XObject") if form.get("/Resources") else None
    for x in (inside.get_object().values() if inside else ()):
        x = x.get_object()
        if x.get("/Subtype") == "/Image":
            yield x
        else:
            yield from _pictures(x)


def _on_white(x):
    """The picture as printed: a stamp is black on a transparent ground, all black without its mask."""
    from PIL import Image
    img = x.decode_as_image()
    img = img[0] if isinstance(img, tuple) else img
    if x.get("/SMask") is None:
        return img.convert("L")
    mask = x["/SMask"].get_object().decode_as_image()
    mask = (mask[0] if isinstance(mask, tuple) else mask).convert("L").resize(img.size)
    page = Image.new("L", img.size, 255)
    page.paste(img.convert("L"), mask=mask)
    return page


def stamped_date(pdf_path):
    """The promulgation date as stamped on the signature page, "18 Mei 2026", or "" when there is none.

    Since 2024 the Ministry of Law stamps it as a picture inside an electronic signature. No text layer has it, and the
    date BPK types by hand is at times a month off or the signing date (Permendag 14/2026: 18 November for 18 May)."""
    tess = _tesseract()
    if not tess:
        return ""
    try:
        from PIL import Image
        root = PdfReader(str(pdf_path)).trailer["/Root"].get_object()
        fields = root["/AcroForm"].get_object()["/Fields"].get_object() if "/AcroForm" in root else []
        fields = [f.get_object() for f in fields]
        for field in fields + [k.get_object() for f in fields for k in f.get("/Kids") or []]:
            if field.get("/FT") != "/Sig" or not (field.get("/AP") or {}).get("/N"):
                continue
            for x in _pictures(field["/AP"]["/N"]):
                w, h = x.get("/Width") or 0, x.get("/Height") or 0
                if not (15 <= h <= 60 and 2 * h <= w <= 420):  # one line of text; signatures and logos are larger
                    continue
                img = _on_white(x)
                img = img.resize((img.width * 4, img.height * 4), Image.LANCZOS)
                framed = Image.new("L", (img.width + 80, img.height + 80), 255)
                framed.paste(img, (40, 40))
                m = re.fullmatch(r"\W*(\d{1,2})\s*([A-Za-z]+)\s*(\d{4})\W*",
                                 tess.image_to_string(framed, lang="ind", config="--psm 7").strip())
                if m:
                    return " ".join(m.groups())
    except Exception:
        pass
    return ""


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
    # hyphenated line breaks, between letters only: "- 4-" above "Pasal 3" is a page number
    t = re.sub(r"([^\W\d_])-\n([^\W\d_])", r"\1\2", t)
    t = re.sub(r"dan/\s*a\s*tau", "dan/atau", t)       # frequent pypdf artefact
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


if __name__ == "__main__":  # self-check
    art = [f"Pasal {n}\n(1) Setiap orang.\n(2) Sebagaimana dimaksud pada ayat (1).\n" for n in range(1, 9)]
    assert not runs_backwards("MEMUTUSKAN:\n" + "".join(art))
    assert runs_backwards("MEMUTUSKAN:\n" + "".join(reversed(art)))
    # articles named one under the other in the elucidation do not count
    assert countdowns("MEMUTUSKAN:\n" + "".join(art) + "x " * 1000 + "\nPENJELASAN\n" + "".join(reversed(art)))[0] == 0
    print("self-check ok")
