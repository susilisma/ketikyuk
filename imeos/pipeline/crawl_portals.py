"""Daily watch of ministry JDIH portals for regulations BPK has not published yet.

BPK (crawl_bpk.py) stays the backbone: structured metadata, validity, amendment links. But it
lists ministry regulations days to months after the ministries post them. This module reads the
public listing pages in PORTALS, turns each entry into an id such as PERBPOM-2026-26, and keeps
the ones BPK does not have in state/portal/<id>.json, with the date they were first seen.
build_site shows them as provisional records naming their portal; each file is deleted as soon as
BPK publishes the same id.

    python crawl_portals.py              # crawl every portal, update state/portal
    python crawl_portals.py --dry        # print what each portal yields, write nothing
    python crawl_portals.py bpom djp     # only these portals

Three kinds of source: HTML listing pages read link by link (most JDIHs), JSON (Kemenkeu's JSON Feed,
which also carries the Customs and Tax directorates' rules; BPJPH's Next.js data), and peraturan.go.id,
the Ministry of Law's database of promulgated regulations, read per issuing ministry ("pgo") for the
ministries whose own JDIH cannot be read (Imigrasi, KLH) or lags behind it (KKP, Kemenhub, ...).
"""
import datetime as dt
import html
import json
import re
import ssl
import sys
import time
from pathlib import Path
from urllib.parse import quote, unquote, urljoin

import requests
from requests.adapters import HTTPAdapter

import classify as C

HERE = Path(__file__).parent
STATE = HERE / "state" / "portal"
BPK_STATE = HERE / "state" / "bpk"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"
DELAY = 1.0
TODAY = dt.date.today()
MAX_DETAILS = 12  # detail pages fetched per portal and run, for entries whose list shows no subject

# link:      regex for an entry's own page; an entry is the page text from one such link to the next
# pdf:       regex for a direct PDF link inside an entry
# minister:  ministry to assume when an entry says only "Keputusan Menteri No. ..."
# dated:     the date printed with an entry is its enactment date
# national:  issuer comes from the regulation itself (national aggregators)
# detail:    read each kept entry's own page for what the list lacks (subject, PDF, enactment date)
# detail_pdf: regex for the rule's download link on its own page when the link has no ".pdf"
# feed:      JSON Feed URL instead of pages; pgo: peraturan.go.id pemrakarsa id instead of pages
# cards:     pages laid out as peraturan.go.id's home page (designation, then the subject link, per card)
PORTALS = {
    "bpom": {"name": "JDIH BPOM", "issuer": "Badan Pengawas Obat dan Makanan",
             "pages": ["https://jdih.pom.go.id/"],
             "link": r"https://jdih\.pom\.go\.id/preview/slide/\d+/", "pdf": r"/download/rule/"},
    "kemnaker": {"name": "JDIH Kemnaker", "issuer": "Kementerian Ketenagakerjaan", "detail": True,
                 "pages": ["https://jdih.kemnaker.go.id/"],
                 "link": r"https://jdih\.kemnaker\.go\.id/peraturan/detail/\d+/", "dated": True},
    "kemendag": {"name": "JDIH Kemendag", "issuer": "Kementerian Perdagangan", "detail": True,
                 "pages": ["https://jdih.kemendag.go.id/"],
                 "link": r"https://jdih\.kemendag\.go\.id/peraturan/[a-z0-9-]+-tahun-\d{4}", "dated": True},
    "kemenkes": {"name": "JDIH Kemenkes", "issuer": "Kementerian Kesehatan", "minister": "Kesehatan", "detail": True,
                 # The home page switched to a fixed "popular" block (Dec 2026); /documents lists the newest,
                 # mostly Director-General decrees that the parser skips, so read a few pages.
                 "pages": [f"https://jdih.kemkes.go.id/documents?page={n}" for n in range(1, 5)],
                 "link": r"https://jdih\.kemkes\.go\.id/documents/[a-z0-9-]+$"},
    "kemenperin": {"name": "JDIH Kemenperin", "issuer": "Kementerian Perindustrian",
                   "pages": ["https://jdih.kemenperin.go.id/"],
                   "link": r"https://jdih\.kemenperin\.go\.id/dokumen/view\?id=\d+", "pdf": r"/dokumen/download\?id="},
    "komdigi": {"name": "JDIH Komdigi", "issuer": "Kementerian Komunikasi dan Digital", "detail": True,
                "detail_pdf": r"/produk_hukum/unduh/id/\d+/",
                "pages": ["https://jdih.komdigi.go.id/"],
                "link": r"https://jdih\.komdigi\.go\.id/produk_hukum/view/id/\d+/"},
    # JSON Feed of the 100 newest documents (about five months), Customs (PER/KEP-x/BC, x/MK/BC) included;
    # the feed has no PDF links, so the entry pages are read for them.
    "kemenkeu": {"name": "JDIH Kemenkeu", "issuer": "Kementerian Keuangan", "detail": True,
                 "feed": "https://jdih.kemenkeu.go.id/feed.json", "dated": True},
    "djp": {"name": "Peraturan Pajak DJP", "issuer": "Direktorat Jenderal Pajak",
            "pages": ["https://pajak.go.id/id/peraturan"],
            "link": r"https://pajak\.go\.id/id/peraturan/[A-Za-z0-9]+-[a-z0-9-]+$"},
    "bpjph": {"name": "JDIH BPJPH", "issuer": "Badan Penyelenggara Jaminan Produk Halal",
              "pages": ["https://jdih.halal.go.id/jdih/klasifikasi/perundangan?page={n}"], "rsc": True},
    # peraturan.go.id per issuing ministry (pemrakarsa id): ahead of BPK by up to ten regulations in
    # Dec 2026. Imigrasi's own JDIH sits behind a proof-of-work check and KLH's loads by script.
    "imipas": {"name": "peraturan.go.id", "issuer": "Kementerian Imigrasi dan Pemasyarakatan", "pgo": 179, "detail": True},
    "klh": {"name": "peraturan.go.id", "issuer": "Kementerian Lingkungan Hidup/Badan Pengendalian Lingkungan Hidup", "pgo": 192, "detail": True},
    "esdm": {"name": "peraturan.go.id", "issuer": "Kementerian Energi dan Sumber Daya Mineral", "pgo": 26, "detail": True},
    "kkp": {"name": "peraturan.go.id", "issuer": "Kementerian Kelautan dan Perikanan", "pgo": 29, "detail": True},
    "kemenhub": {"name": "peraturan.go.id", "issuer": "Kementerian Perhubungan", "pgo": 69, "detail": True},
    "atrbpn": {"name": "peraturan.go.id", "issuer": "Kementerian Agraria dan Tata Ruang/Badan Pertanahan Nasional", "pgo": 91, "detail": True},
    "kementan": {"name": "peraturan.go.id", "issuer": "Kementerian Pertanian", "pgo": 47, "detail": True},
    "kemenhut": {"name": "peraturan.go.id", "issuer": "Kementerian Kehutanan", "pgo": 28, "detail": True},
    "umkm": {"name": "peraturan.go.id", "issuer": "Kementerian Usaha Mikro, Kecil, dan Menengah", "pgo": 194, "detail": True},
    "investasi": {"name": "peraturan.go.id", "issuer": "Kementerian Investasi dan Hilirisasi/BKPM", "pgo": 216, "detail": True},
    # The home page's tabs (UU, PP, Perpres, Permen, agency rules) read card by card: each card prints
    # its number before the subject link, so reading from link to link paired each subject with the
    # next card's number (PMK 84/2026's subject filed as PMK 83/2026, until Dec 2026).
    "setneg": {"name": "peraturan.go.id", "national": True, "cards": True,
               "pages": ["https://peraturan.go.id/"]},
    "jdihn": {"name": "JDIH Nasional", "national": True,
              "pages": ["https://jdihn.go.id/"],
              "link": r"https://jdihn\.go\.id/doc/\d+$"},
}

# Long names -> short forms, matched at the start of the (normalised) label. Peraturan forms use
# BPK's codes so that a BPK record and a portal entry for the same regulation share an id.
FORMS = [
    (r"undang[ -]undang", "UU"),
    (r"peraturan pemerintah pengganti", "PERPPU"),
    (r"peraturan pemerintah", "PP"),
    (r"peraturan presiden", "PERPRES"),
    (r"keputusan presiden", "KEPPRES"),
    (r"instruksi presiden", "INPRES"),
    (r"peraturan menteri keuangan", "PMK"),
    (r"keputusan menteri keuangan", "KMK"),
    (r"peraturan menteri perdagangan", "PERMENDAG"),
    (r"keputusan menteri perdagangan", "KEPMENDAG"),
    (r"peraturan menteri perindustrian", "PERMENPERIN"),
    (r"keputusan menteri perindustrian", "KEPMENPERIN"),
    (r"peraturan menteri ketenagakerjaan", "PERMENAKER"),
    (r"keputusan menteri ketenagakerjaan", "KEPMENAKER"),
    (r"peraturan menteri kesehatan", "PERMENKES"),
    (r"keputusan menteri kesehatan", "KEPMENKES"),
    (r"surat edaran menteri kesehatan", "SEMENKES"),
    (r"peraturan menteri komunikasi", "PERMENKOMINFO"),  # BPK files Komdigi regulations under this code
    (r"keputusan menteri komunikasi", "KEPMENKOMDIGI"),
    (r"surat edaran menteri komunikasi", "SEMENKOMDIGI"),
    (r"peraturan menteri investasi", "PERBKPM"),
    (r"peraturan menteri imigrasi", "PERMENIMIPAS"),
    (r"peraturan menteri hukum(?! dan)", "PERMENKUM"),  # company registration (AHU), IP; not the old Kumham
    (r"peraturan menteri energi", "PERMENESDM"),
    (r"peraturan menteri kelautan", "PERMENKKP"),
    (r"peraturan menteri perhubungan", "PERMENHUB"),
    (r"peraturan menteri agraria", "PERMENATRBPN"),
    (r"peraturan menteri lingkungan hidup(?! dan kehutanan)", "PERMENLH"),
    (r"peraturan menteri kehutanan", "PERMENHUT"),
    (r"peraturan menteri usaha mikro", "PERMENUMKM"),
    (r"peraturan menteri pertanian", "PERMENTAN"),
    (r"peraturan (?:kepala )?badan pengawas obat", "PERBPOM"),
    (r"keputusan kepala badan pengawas obat", "KEPBPOM"),
    (r"peraturan badan penyelenggara jaminan produk halal", "PERBPJPH"),
    (r"keputusan kepala badan penyelenggara jaminan produk halal", "KEPBPJPH"),
]
FORMS = [(re.compile(p), f) for p, f in FORMS]
DJ_FORMS = {("PER", "PJ"): "PERDIRJENPAJAK", ("KEP", "PJ"): "KEPDIRJENPAJAK", ("SE", "PJ"): "SEDIRJENPAJAK",
            ("PER", "BC"): "PERDIRJENBC", ("KEP", "BC"): "KEPDIRJENBC", ("SE", "BC"): "SEDIRJENBC"}
SLUG_FORMS = {"uu": "UU", "perppu": "PERPPU", "pp": "PP", "perpres": "PERPRES", "keppres": "KEPPRES", "inpres": "INPRES"}
FORM_LONG = {"UU": "Undang-Undang", "PERPPU": "Peraturan Pemerintah Pengganti Undang-Undang",
             "PP": "Peraturan Pemerintah", "PERPRES": "Peraturan Presiden", "KEPPRES": "Keputusan Presiden",
             "INPRES": "Instruksi Presiden", "PMK": "Peraturan Menteri Keuangan", "KMK": "Keputusan Menteri Keuangan",
             "PERDIRJENPAJAK": "Peraturan Direktur Jenderal Pajak", "KEPDIRJENPAJAK": "Keputusan Direktur Jenderal Pajak",
             "SEDIRJENPAJAK": "Surat Edaran Direktur Jenderal Pajak", "PERDIRJENBC": "Peraturan Direktur Jenderal Bea dan Cukai",
             "KEPDIRJENBC": "Keputusan Direktur Jenderal Bea dan Cukai", "SEDIRJENBC": "Surat Edaran Direktur Jenderal Bea dan Cukai"}
# Regulations proper; Keputusan and Surat Edaran are kept only when they touch a business topic.
REG_FORMS = {"UU", "PERPPU", "PP", "PERPRES", "PMK", "PERMENDAG", "PERMENPERIN", "PERMENAKER", "PERMENKES",
             "PERMENKOMINFO", "PERBKPM", "PERBPOM", "PERBPJPH", "PERDIRJENPAJAK", "PERDIRJENBC", "PERMENIMIPAS",
             "PERMENESDM", "PERMENKKP", "PERMENHUB", "PERMENATRBPN", "PERMENLH", "PERMENHUT", "PERMENUMKM", "PERMENTAN",
             "PERMENKUM"}
# The agency's own housekeeping, and routine rate notices (weekly tax exchange rates, monthly
# interest rates) that would bury the actual rule changes.
ADMIN = re.compile(
    r"tunjangan kinerja|tata naskah|klasifikasi arsip|anti korupsi|pengawasan intern|berbasis elektronik|"
    r"belanja pegawai|reformasi birokrasi|zona integritas|standar biaya|dana alokasi|rencana strategis|"
    r"organisasi dan tata kerja|penghargaan|jabatan fungsional|disiplin pegawai|aparatur sipil|pegawai negeri|"
    r"satuan kerja|barang milik negara|pakaian dinas|kode etik|gratifikasi|perjalanan dinas|pendelegasian|"
    r"pelimpahan wewenang|kelompok kerja|tim kerja|panitia|tugas belajar|kehumasan|hibah|program penyusunan|"
    r"peta jabatan|kelas jabatan|benturan kepentingan|manajemen risiko|satu data|layanan informasi publik|"
    r"pengaduan|kurikulum|proses bisnis|keamanan informasi|unit pelaksana teknis|standar pelayanan|"
    r"kompensasi layanan|daftar data|sarana dan prasarana kantor|kompetensi teknis jabatan|kamus kompetensi|"
    r"nilai kurs sebagai dasar|tarif bunga sebagai dasar|harga patokan ekspor|harga referensi|harga ekspor untuk penghitungan|"
    r"retensi arsip|arsip dinamis|pembentukan peraturan|konflik kepentingan|bantuan pemerintah|pelaksana harian|"
    r"pelaksana tugas|peserta didik|satuan pendidikan|"
    # the halal agency's own machinery (auditors, examiners, labs) and the free scheme for local micro firms
    r"pelatihan pengawas|auditor halal|akreditasi lembaga pemeriksa|laboratorium pengujian kehalalan|"
    r"sertifikasi halal gratis|halal bagi pelaku usaha mikro", re.I)
# Words that only name the issuer ("... pada Badan Penyelenggara Jaminan Produk Halal") must not
# make a housekeeping decision look like a halal or health rule.
ISSUER_WORDS = re.compile(
    r"badan penyelenggara jaminan produk halal|badan pengawas obat dan makanan|kementerian \w+(?: dan \w+)?|"
    r"(?<!alat )\bkesehatan\b", re.I)

LONG = re.compile(
    r"(?P<label>(?:Peraturan|Keputusan|Surat\s+Edaran|Instruksi|Undang\s*-\s*Undang)\b"
    r"(?:\s+(?!Nomor\b|No\b)[A-Za-z(),/&-]+){0,14}?)"
    r"\s*,?\s*(?:Republik\s+Indonesia\s*)?(?:Nomor|No\.?)\s*:?\s*"
    r"(?P<num>[A-Za-z0-9][A-Za-z0-9.\-]*(?:\s*/\s*[A-Za-z0-9.\-]+)*)"
    r"(?:\s+(?:Tahun|Th\.?)\s*(?P<year>(?:19|20)\d\d))?", re.I)
DJ = re.compile(r"\b(PER|KEP|SE)\s*-\s*(\d+)\s*/\s*(PJ|BC)\s*/\s*((?:19|20)\d\d)\b", re.I)
MK = re.compile(r"\b(PMK|KMK)\s+(?:Nomor\s+|No\.?\s*)?(\d+)\s+Tahun\s+((?:19|20)\d\d)\b", re.I)
MK_SLASH = re.compile(r"\b(PMK|KMK)\s+(?:Nomor\s+|No\.?\s*)?(\d+(?:\s*/\s*[A-Z0-9.]+)+?)\s*/\s*((?:19|20)\d\d)\b", re.I)
SLUG = re.compile(r"\b(uu|perppu|pp|perpres|keppres|inpres)[- ]no[- ](\d+)[- ]tahun[- ]((?:19|20)\d\d)\b", re.I)

MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "mei": 5, "may": 5, "jun": 6, "jul": 7, "agu": 8, "agt": 8,
          "ags": 8, "aug": 8, "sep": 9, "okt": 10, "oct": 10, "nov": 11, "des": 12, "dec": 12}
DATE = re.compile(r"\b(\d{1,2})\s+(Jan|Feb|Mar|Apr|Mei|May|Jun|Jul|Agu|Agt|Ags|Aug|Sep|Okt|Oct|Nov|Des|Dec)[a-z]*\.?\s+((?:19|20)\d\d)\b", re.I)
# Card furniture that follows the subject. Kept narrow: subjects themselves contain words like
# "Detail" (Rencana Detail Tata Ruang) or "ditetapkan".
JUNK = re.compile(
    r"\s(?:Lihat Regulasi|Lihat Detail|Lihat Dokumen|Selengkapnya|Download\b|Unduh\b|Abstrak\b|"
    r"[\d.,]+\s*(?:x|kali)\s+di(?:unduh|akses|lihat|baca)|(?:Ditetapkan|Diundangkan)\s+(?:pada\s+)?(?:tanggal\s+)?\d|"
    r"Status\s*:|Masih Berlaku\b|Tidak Berlaku\b|Subjek\s*:|T\.E\.U|Badan/Pengarang)", re.I)
TRAILER = re.compile(r"(?:\s+(?:Detail|Lihat|PDF|Download|Unduh))+$", re.I)
SMALL = {"dan", "atau", "di", "ke", "dari", "yang", "untuk", "pada", "dalam", "atas", "sebagai", "dengan",
         "tentang", "oleh", "bagi", "serta", "terhadap", "melalui", "secara", "antara"}


class _SystemTrust(HTTPAdapter):
    """Verify against the operating system's certificate store. Some portals (jdihn.go.id) omit
    an intermediate certificate that Windows already has but requests' own bundle does not."""

    def init_poolmanager(self, *args, **kwargs):
        kwargs["ssl_context"] = ssl.create_default_context()
        return super().init_poolmanager(*args, **kwargs)


SESSION = requests.Session()
SESSION.mount("https://", _SystemTrust())


def get(url):
    headers = {"User-Agent": UA, "Accept-Language": "id,en;q=0.8"}
    try:
        r = SESSION.get(url, headers=headers, timeout=60)
    except requests.exceptions.SSLError:
        r = requests.get(url, headers=headers, timeout=60)  # requests' bundle may know a root the OS lacks
    r.raise_for_status()
    r.encoding = r.apparent_encoding if not r.encoding or r.encoding.lower() == "iso-8859-1" else r.encoding
    time.sleep(DELAY)
    return r.text


def text_of(fragment):
    fragment = re.sub(r"<(script|style)\b.*?</\1>", " ", fragment, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def iso_date(s):
    m = DATE.search(s or "")
    if not m:
        return None
    try:
        return dt.date(int(m.group(3)), MONTHS[m.group(2)[:3].lower()], int(m.group(1))).isoformat()
    except ValueError:
        return None


def tidy_case(s):
    """'PERUBAHAN ATAS UNDANG-UNDANG' or a lower-case URL slug -> 'Perubahan atas Undang-Undang'."""
    letters = [c for c in s if c.isalpha()]
    upper = sum(c.isupper() for c in letters)
    if not letters or 0.05 * len(letters) < upper < 0.8 * len(letters):
        return s
    words = s.lower().split()
    return " ".join(w if (i and w in SMALL) else w[:1].upper() + w[1:] for i, w in enumerate(words))


def form_of_label(label, minister=None):
    lab = re.sub(r"\s+", " ", label.lower().replace("republik indonesia", " ")).strip(" ,")
    if minister and re.fullmatch(r"(peraturan|keputusan|surat edaran) menteri|surat edaran", lab):
        lab = f"{lab} {minister.lower()}"
    for rx, form in FORMS:
        if rx.match(lab):
            return form
    return None


def seq_of(num, form):
    """Number used in the id: '84' -> '84', 'HK.01.07/MENKES/1450/2026' -> '1450', '57/MK/EF.2/2026' -> '57-EF2'."""
    num = re.sub(r"\s+", "", num)
    m = re.match(r"(\d+)", num)
    if m:
        n = str(int(m.group(1)))
        parts = [p for p in num.split("/")[1:] if not re.fullmatch(r"(?:19|20)\d\d", p)]
        if form == "KMK" and parts:  # numbering restarts per issuing unit: 57/MK/EF.2/2026, 37/MK/PK/2026
            unit = parts[1:] if parts[0].upper() == "MK" and len(parts) > 1 else parts
            n += "-" + re.sub(r"[^A-Z0-9]", "", "".join(unit).upper())
        return n
    m = re.search(r"/(\d+)/(?:19|20)\d\d$", num)
    return str(int(m.group(1))) if m else None


def designation(text, minister=None):
    """Earliest regulation designation in text: dict(form, num, year, label, start, end) or None."""
    found = []
    for m in LONG.finditer(text or ""):
        form = form_of_label(m.group("label"), minister)
        if not form:
            continue
        num = re.sub(r"\s+", "", m.group("num")).rstrip(".")
        year = m.group("year") or (re.search(r"/((?:19|20)\d\d)$", num) or [None, None])[1]
        if year:
            found.append({"form": form, "num": num, "year": int(year), "label": m.group("label"),
                          "start": m.start(), "end": m.end()})
            break
    for rx, kind in ((DJ, "dj"), (MK, "mk"), (MK_SLASH, "mks"), (SLUG, "slug")):
        m = rx.search(text or "")
        if not m:
            continue
        if kind == "dj":
            form, num, year = DJ_FORMS[(m.group(1).upper(), m.group(3).upper())], f"{m.group(1).upper()}-{m.group(2)}/{m.group(3).upper()}/{m.group(4)}", m.group(4)
        elif kind == "mk":
            form, num, year = m.group(1).upper(), m.group(2), m.group(3)
        elif kind == "mks":
            form, num, year = m.group(1).upper(), re.sub(r"\s+", "", m.group(2)) + "/" + m.group(3), m.group(3)
        else:
            form, num, year = SLUG_FORMS[m.group(1).lower()], m.group(2), m.group(3)
        found.append({"form": form, "num": num, "year": int(year), "label": FORM_LONG.get(form, form),
                      "start": m.start(), "end": m.end()})
    if not found:
        return None
    d = min(found, key=lambda x: x["start"])
    d["seq"] = seq_of(d["num"] if d["form"] not in DJ_FORMS.values() else d["num"].split("-", 1)[1], d["form"])
    return d if d["seq"] else None


def clean_about(s):
    s = re.sub(r"^[\s:;,.\-–—|]+", "", s or "")
    s = re.sub(r"^(?:\d{1,2}\s+\w+\.?\s+(?:19|20)\d\d\s+)+", "", s)  # a date printed between number and subject
    s = re.sub(r"^tentang\s*:?\s*", "", s, flags=re.I)
    m = JUNK.search(" " + s)
    if m:
        s = s[:max(0, m.start() - 1)]
    s = tidy_case(TRAILER.sub("", s).strip(" .,;:-|"))
    if len(s) < 8 or LONG.match(s) or DJ.match(s) or MK.match(s):
        return None  # empty, or just the designation again
    return s[:400]


def entries(spec, page_url, page):
    """[(href, link_text, entry_text, pdf)] in page order, one per distinct entry link."""
    link = re.compile(spec["link"])
    anchors = []
    for m in re.finditer(r"<a\b([^>]*)>(.*?)</a>", page, re.S | re.I):
        h = re.search(r"""href\s*=\s*["']([^"']+)["']""", m.group(1), re.I)
        if h:
            href = urljoin(page_url, html.unescape(h.group(1)).strip())
            anchors.append((m.start(), href, text_of(m.group(2))))
    keep = [a for a in anchors if link.match(a[1])]
    out, i = [], 0
    while i < len(keep):
        start, href = keep[i][0], keep[i][1]
        j, texts = i, []
        while j < len(keep) and keep[j][1] == href:
            texts.append(keep[j][2])
            j += 1
        end = keep[j][0] if j < len(keep) else start + 4000
        pdf = next((a[1] for a in anchors if start <= a[0] < end and spec.get("pdf") and re.search(spec["pdf"], a[1])), None)
        out.append((href, " ".join(t for t in texts if t), text_of(page[start:end]), pdf))
        i = j
    return out


def slug_text(href):
    return re.sub(r"[-+_/]+", " ", unquote(href.rsplit("/", 1)[-1]))


def item_from_entry(key, spec, href, link_text, entry_text, pdf):
    minister = spec.get("minister")
    for src in (link_text, entry_text, slug_text(href)):
        d = designation(src, minister)
        if d:
            break
    else:
        return None
    about = clean_about(src[d["end"]:])
    if not about:  # subject printed apart from the number (peraturan.go.id, JDIHN, DJP)
        for s in (link_text, entry_text):
            if s and s is not src:
                dd = designation(s, minister)
                about = clean_about(s[dd["end"]:] if dd else s)
                if about:
                    break
    if about and about.endswith(("…", "...")):  # card text cut short; Kemendag keeps the full title in the URL
        slug = slug_text(href)
        ds = designation(slug, minister)
        full = clean_about(slug[ds["end"]:]) if ds else None
        if full and len(full) > len(about.rstrip(".…")):
            about = full
    date = iso_date(entry_text)
    return make_item(key, spec, d, about, href, pdf, date if spec.get("dated") else None, None, date)


def make_item(key, spec, d, about, href, pdf, enacted, promulgated, listed, status=None, subject=""):
    label = re.sub(r"\s+", " ", d["label"]).strip(" ,")
    if spec.get("minister") and re.fullmatch(r"(?i)(peraturan|keputusan|surat edaran) menteri", label):
        label += " " + spec["minister"]
    label = label[:1].upper() + label[1:]
    num = d["num"]
    title = f"{label} Nomor {num}" + ("" if re.search(r"/(?:19|20)\d\d$", num) else f" Tahun {d['year']}")
    if about:
        title += f" tentang {about}"
    return {
        "id": f"{d['form']}-{d['year']}-{d['seq']}", "source": "portal", "portal": key, "portal_name": spec["name"],
        "url": quote(href, safe=":/?=&%#+"), "form": d["form"], "form_long": label, "number": d["seq"],
        "number_raw": num, "year": d["year"], "title": title, "about": about or title,
        "issuer": label if spec.get("national") else spec["issuer"], "subject": subject, "field": "",
        "date_enacted": enacted, "date_promulgated": promulgated, "date_effective": None, "date_listed": listed,
        "gazette": None, "status_bpk": "Berlaku" if (status or "").lower() == "berlaku" else None,
        "relations": relations(about, d["form"], spec.get("minister")), "abstract": "", "note": "",
        "citations": [], "pdf": [quote(pdf, safe=":/?=&%#+")] if pdf else [],
    }


def relations(about, form, minister=None):
    """'Perubahan Kedua atas Peraturan ... Nomor 10 Tahun 2022 ...' -> Mengubah PERMENAKER-2022-10."""
    m = re.match(r"(Perubahan|Pencabutan)\b", about or "", re.I)
    if not m:
        return []
    d = designation(about, minister)
    if not d or d["form"] != form:
        return []
    kind = "Mengubah" if m.group(1).lower() == "perubahan" else "Mencabut"
    return [{"type": kind, "target": f"{d['form']}-{d['year']}-{d['seq']}", "label": f"{d['form']} {d['num']}" +
             ("" if re.search(r"/(?:19|20)\d\d$", d["num"]) else f"/{d['year']}"), "source": "portal-title"}]


# PDFs beside a rule on its page that are not the rule
NOT_THE_RULE = re.compile(r"abstra|data_?dukung|naskah_?akademi|infografi|ringkasan", re.I)


def detail(href, minister=None, pdf_rx=None):
    """Subject, PDF and enactment date from an entry's own page, for lists that print only the number
    (Kemenkes: "Judul ... T.E.U ... Tgl. Penetapan 14 Sep 2026", PDF under /storage/documents/pdfs/)
    or no PDF (Kemendag, Kemnaker, Komdigi). pdf_rx: the portal's download links that lack ".pdf"."""
    page = get(href)
    t = text_of(page)
    out = {"about": None, "pdf": None, "date": None}
    m = re.search(r"\bJudul\s*:?\s*(.{10,600}?)\s+(?:T\.E\.U|Badan/Pengarang|No\. Peraturan|Nomor Peraturan|"
                  r"Jenis/Bentuk|Tipe Dokumen|Singkatan|Tahun Terbit|Tempat Penetapan)", t)
    if m:
        d = designation(m.group(1), minister)
        out["about"] = clean_about(m.group(1)[d["end"]:]) if d else clean_about(m.group(1))
    # Linked or embedded (Kemendag shows the rule only in an iframe, Kemnaker in a lazy-loaded one:
    # data-src="...pdf#toolbar=0"), in page order, skipping the abstract and supporting data that
    # Kemnaker links before the rule itself.
    for m in re.finditer(r"""(?:href|src|data-src)\s*=\s*["']([^"'#]+?\.pdf)(?:[#?][^"']*)?["']""", page, re.I):
        url = html.unescape(m.group(1))
        viewer = re.search(r"[?&]file=([^&]+)", url)
        if viewer:  # PDF.js viewer: the document is its file parameter
            url = unquote(viewer.group(1))
        if not NOT_THE_RULE.search(url.rsplit("/", 1)[-1]):
            out["pdf"] = urljoin(href, url)
            break
    if not out["pdf"] and pdf_rx:  # download links without ".pdf" (Komdigi's /produk_hukum/unduh/...)
        m = re.search(r"""href\s*=\s*["']([^"']*(?:%s)[^"']*)["']""" % pdf_rx, page, re.I)
        if m:
            out["pdf"] = urljoin(href, html.unescape(m.group(1)))
    when = re.search(r"(?:(?:Tgl\.?|Tanggal)\s+Penetapan|Ditetapkan\s+Tanggal)\s*:?\s*(\d{1,2}\s+\w+\.?\s+(?:19|20)\d\d)", t)
    if when:
        out["date"] = iso_date(when.group(1))
    return out


RSC_FIELDS = ["judul", "nomor_dokumen", "tanggal_penetapan", "tanggal_pengundangan", "subjek", "status", "lampiran_file_id"]


def rsc_items(key, spec, page):
    """BPJPH (Next.js): every list item is a JSON object embedded in the page's flight data."""
    starts = [m.start() for m in re.finditer(r'\\"id\\":\\"[0-9a-f-]{36}\\",\\"dokumen_tipe_id', page)]
    out = []
    for i, s in enumerate(starts):
        seg = page[s: starts[i + 1] if i + 1 < len(starts) else s + 8000]
        uid = re.search(r'[0-9a-f-]{36}', seg).group(0)
        f = {}
        for name in RSC_FIELDS:  # string values end at the quote that precedes the next key or the brace
            m = re.search(r'\\"%s\\":\\"(.*?)\\"(?:,\\"|\})' % name, seg)
            f[name] = re.sub(r"\s+", " ", m.group(1).replace('\\\\\\"', '"')).strip() if m else None
        d = designation(f["judul"] or "", spec.get("minister"))
        if not d:
            continue
        about = clean_about((f["judul"] or "")[d["end"]:])
        pdf = ("https://jdih.halal.go.id/api/jdih/pdf?path=" + quote(f["lampiran_file_id"], safe="")) if f["lampiran_file_id"] else None
        out.append(make_item(key, spec, d, about, f"https://jdih.halal.go.id/jdih/dokumen/{uid}", None,
                             f["tanggal_penetapan"], f["tanggal_pengundangan"], f["tanggal_penetapan"],
                             f["status"], (f["subjek"] or "").title()))
        if pdf:
            out[-1]["pdf"] = [pdf]
    return out


def feed_items(key, spec):
    """Kemenkeu's JSON Feed: title is the designation ("PMK 88 TAHUN 2026", "KEP-267/BC/2026",
    "KMK 59/MK/EF.2/2026", or bare "81/MK/BC/2026" / "15/BC/2026"), content_html the subject and
    date_modified the enactment date (not the upload date, so the feed is not in upload order)."""
    out, lookups = [], 0
    for e in json.loads(get(spec["feed"])).get("items", []):
        title = re.sub(r"\s+", " ", e.get("title") or "").strip()
        href = e.get("url") or e.get("id") or ""
        if re.match(r"\d+/MK/", title):  # a KMK numbered by its issuing unit
            title = "KMK " + title
        bare = re.fullmatch(r"(\d+)/(BC|PJ)/((?:19|20)\d\d)", title)
        if bare:  # regulation or decision? The entry's page names its PDF "PER-15_BC_2026.pdf"
            if lookups >= 5:
                continue
            lookups += 1
            try:
                page = get(href)
            except Exception:
                continue
            kind = re.search(r"/(PER|KEP|SE)-\d+_(?:BC|PJ)_\d{4}\.pdf", page) or \
                re.search(r"Singkatan Jenis\s*(?:<[^>]*>\s*)*(PER|KEP|SE)", page)
            if not kind:
                continue
            title = f"{kind.group(1)}-{bare.group(1)}/{bare.group(2)}/{bare.group(3)}"
        d = designation(title)
        if not d:
            continue
        date = (e.get("date_modified") or "")[:10] or None
        out.append(make_item(key, spec, d, clean_about(text_of(e.get("content_html") or "")), href, None,
                             date, None, date))
        if d["form"].endswith("DIRJENBC") or "/MK/BC/" in title:
            out[-1]["issuer"] = "Direktorat Jenderal Bea dan Cukai"
        elif d["form"].endswith("DIRJENPAJAK"):
            out[-1]["issuer"] = "Direktorat Jenderal Pajak"
    return out


PGO = "https://peraturan.go.id/permen?pemrakarsa={pid}&tahun={year}&page={n}"


def pgo_items(key, spec):
    """peraturan.go.id, one ministry: a card per regulation with the designation in its first
    paragraph, the subject as the link to the regulation's page and the PDF under /files/. The list
    is not sorted, so every page of the current year is read (and of last year in January–February)."""
    out = []
    for year in [TODAY.year] + ([TODAY.year - 1] if TODAY.month <= 2 else []):
        seen = set()
        for n in range(1, 11):
            page = get(PGO.format(pid=spec["pgo"], year=year, n=n))
            new = 0
            for card in page.split('<div class="strip grid">')[1:]:
                head = re.search(r"<p[^>]*>(.*?)</p>", card, re.S)
                link = re.search(r"""<a\b[^>]*href=["'](/id/[^"'#]+)["'][^>]*>(.*?)</a>""", card, re.S)  # not the year tag "/id/#"
                if not head or not link:
                    continue
                d = designation(text_of(head.group(1)), spec.get("minister"))
                if not d or (d["form"], d["seq"]) in seen:
                    continue
                seen.add((d["form"], d["seq"]))
                new += 1
                pdf = re.search(r"""href=["'](/files/[^"']+\.pdf)["']""", card, re.I)
                pdf = urljoin("https://peraturan.go.id/", html.unescape(pdf.group(1))) if pdf else None
                href = urljoin("https://peraturan.go.id/", html.unescape(link.group(1)))
                if re.match(r"https://peraturan\.go\.id/id/-", href):  # page slug missing its form
                    href = pdf or PGO.format(pid=spec["pgo"], year=year, n=n)
                out.append(make_item(key, spec, d, clean_about(text_of(link.group(2))), href, pdf, None, None, None))
            if not new or f"page={n + 1}" not in page:
                break
    return out


def card_items(key, spec, page):
    """peraturan.go.id's home page: a card per regulation, its first paragraph holding the designation,
    a <br> and the subject as the link to the regulation's page, then the enactment and promulgation
    dates and the PDF under /files/ (/files2/ holds English translations, not used)."""
    out = []
    for card in page.split('<div class="strip_booking">')[1:]:
        head = re.search(r"<p[^>]*>(.*?)</p>", card, re.S)
        if not head:
            continue
        label = re.split(r"<br\b", head.group(1), maxsplit=1, flags=re.I)[0]
        link = re.search(r"""<a\b[^>]*href=["'](/id/[^"'#]+)["'][^>]*>(.*?)</a>""", head.group(1), re.S)
        d = designation(text_of(label), spec.get("minister"))
        if not d or not link:
            continue
        pdf = re.search(r"""href=["'](/files/[^"']+\.pdf)["']""", card, re.I)
        pdf = urljoin("https://peraturan.go.id/", html.unescape(pdf.group(1))) if pdf else None
        dates = {k: iso_date(v) for k, v in re.findall(r"Tanggal\s+(Penetapan|Pengundangan)\s*</strong>\s*([^<]+)", card)}
        out.append(make_item(key, spec, d, clean_about(text_of(link.group(2))),
                             urljoin("https://peraturan.go.id/", html.unescape(link.group(1))), pdf,
                             dates.get("Penetapan"), dates.get("Pengundangan"), dates.get("Pengundangan")))
    return out


def crawl_portal(key, log=print):
    spec = PORTALS[key]
    items = []
    if spec.get("feed"):
        return feed_items(key, spec)
    if spec.get("pgo"):
        return pgo_items(key, spec)
    if spec.get("cards"):
        return [it for url in spec["pages"] for it in card_items(key, spec, get(url))]
    if spec.get("rsc"):
        first = get(spec["pages"][0].format(n=1))
        total = int((re.search(r'\\"totalPages\\":(\d+)', first) or [0, 1])[1])
        items += rsc_items(key, spec, first)
        for n in range(2, min(total, 30) + 1):
            items += rsc_items(key, spec, get(spec["pages"][0].format(n=n)))
        return items
    for url in spec["pages"]:
        page = get(url)
        for href, link_text, entry_text, pdf in entries(spec, url, page):
            it = item_from_entry(key, spec, href, link_text, entry_text, pdf)
            if it:
                items.append(it)
    return items


def wanted(it):
    if it["year"] < TODAY.year - 1:
        return False
    about = it["about"] if it["about"] != it["title"] else ""
    if about and (ADMIN.search(about) or C.LOW_VALUE.search(about)):
        return False
    if it["form"] in REG_FORMS:
        return True
    # Keputusan / Surat Edaran: only when the subject itself, without the issuer's name, has a business topic
    return bool(about) and bool(C.classify(ISSUER_WORDS.sub(" ", about)))


def bpk_ids():
    ids = set()
    for f in BPK_STATE.glob("*.json"):
        try:
            ids.add(json.loads(f.read_text("utf8"))["id"])
        except (ValueError, KeyError):
            pass
    return ids


def _content(rec):
    return {k: v for k, v in rec.items() if k not in ("fetched_at", "first_seen")}


def crawl(keys=None, dry=False, log=print):
    """Returns a list of change dicts like crawl_bpk.crawl, for the daily log."""
    known = bpk_ids()
    STATE.mkdir(parents=True, exist_ok=True)
    existing = {f.stem: json.loads(f.read_text("utf8")) for f in STATE.glob("*.json")}
    changes, seen, dropped = [], set(), set()
    for key in keys or PORTALS:
        try:
            items = crawl_portal(key, log)
        except Exception as e:  # one portal down must not stop the others
            log(f"  portal {key}: failed ({type(e).__name__}: {str(e)[:120]})")
            continue
        uniq = {}
        for it in items:
            uniq.setdefault(it["id"], it)
        # An id already listed by an earlier portal in PORTALS stays with that portal (no flip-flopping).
        cands = [it for it in uniq.values()
                 if it["id"] not in known and it["id"] not in seen and it["year"] >= TODAY.year - 1]
        details = 0
        for it in cands:
            need_about = it["about"] == it["title"]
            need_more = bool(PORTALS[key].get("detail")) and not (it["pdf"] and it["date_enacted"])
            if not (need_about or need_more):
                continue
            old = existing.get(it["id"])
            if old and (old.get("detail_read") or old.get("pdf")) and (not need_about or old.get("about") != old.get("title")):
                # looked up on an earlier run
                if need_about:
                    it.update(about=old["about"], title=old["title"], relations=old.get("relations", []))
                it.update(pdf=it["pdf"] or old.get("pdf") or [], date_enacted=it["date_enacted"] or old.get("date_enacted"),
                          detail_read=bool(old.get("detail_read")))
                continue
            if details >= MAX_DETAILS or (not need_about and not wanted(it)):
                continue
            details += 1
            try:
                info = detail(it["url"], PORTALS[key].get("minister"), PORTALS[key].get("detail_pdf"))
            except Exception:
                info = {}
            if need_about and info.get("about"):
                it.update(about=info["about"], title=f"{it['title']} tentang {info['about']}",
                          relations=relations(info["about"], it["form"], PORTALS[key].get("minister")))
            if info.get("pdf") and not it["pdf"]:
                it["pdf"] = [info["pdf"]]
            if info.get("date") and not it["date_enacted"]:
                it["date_enacted"] = info["date"]
            it["detail_read"] = bool(info)
        if PORTALS[key].get("detail") and not dry:
            # Kept entries saved before detail pages were read for the PDF and date, or that have since
            # scrolled off the listing: fill them in from their own page (within the same budget).
            for rid, old in existing.items():
                if details >= MAX_DETAILS:
                    break
                if old.get("portal") != key or old.get("pdf") or old.get("detail_read") or rid in uniq:
                    continue
                details += 1
                try:
                    info = detail(old["url"], PORTALS[key].get("minister"), PORTALS[key].get("detail_pdf"))
                except Exception:
                    continue
                if info:
                    old.update(pdf=[info["pdf"]] if info.get("pdf") else old.get("pdf", []),
                               date_enacted=old.get("date_enacted") or info.get("date"), detail_read=True,
                               fetched_at=dt.datetime.now().isoformat(timespec="seconds"))
                    (STATE / f"{rid}.json").write_text(json.dumps(old, ensure_ascii=False, indent=1), "utf8")
        fresh = [it for it in cands if wanted(it)]
        dropped |= {it["id"] for it in cands if not wanted(it)}
        log(f"  portal {key}: {len(uniq)} entries, {len(cands)} recent and not on BPK, {len(fresh)} kept")
        for it in fresh:
            seen.add(it["id"])
            if dry:
                log(f"    {it['id']:28s} {it['date_enacted'] or it['date_listed'] or '':10s} {it['title'][:110]}")
                continue
            old = existing.get(it["id"])
            if old and _content(old) == _content(it):
                continue
            it["first_seen"] = (old or {}).get("first_seen") or TODAY.isoformat()
            it["fetched_at"] = dt.datetime.now().isoformat(timespec="seconds")
            (STATE / f"{it['id']}.json").write_text(json.dumps(it, ensure_ascii=False, indent=1), "utf8")
            if not old:
                changes.append({"id": it["id"], "kind": "portal_new", "portal": key, "title": it["title"]})
    if not dry:
        # BPK caught up, too old to be news, or listed again but filtered out now: drop the copy.
        # (A record that merely scrolled off its listing stays until BPK publishes it.)
        for rid, rec in existing.items():
            if rid in known or rec.get("year", 0) < TODAY.year - 1 or (rid in dropped and rid not in seen):
                (STATE / f"{rid}.json").unlink()
                if rid in known:
                    changes.append({"id": rid, "kind": "portal_on_bpk", "portal": rec.get("portal")})
    return changes


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    ch = crawl(args or None, dry="--dry" in sys.argv)
    print(f"portal changes: {len(ch)}")
