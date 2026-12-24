"""Regulation number normalisation and citation extraction.

Canonical id:  <FORM>-<YEAR>-<NUMBER>      e.g. PMK-2022-204, PP-2025-28, UU-2023-6
The numbering of most forms restarts every year, so (form, year, number) is
unique. Old-style numbers such as "204/PMK.07/2022" keep the echelon code in
`number_raw` for display but collapse to the leading integer for the id.
"""
import re

# Long Indonesian names -> short form. Order matters: longest/most specific first.
FORM_NAMES = [
    (r"undang[- ]undang dasar", "UUD"),
    (r"peraturan pemerintah pengganti undang[- ]undang|perppu|perpu", "PERPPU"),
    (r"undang[- ]undang|\buu\b", "UU"),
    (r"peraturan pemerintah|\bpp\b", "PP"),
    (r"peraturan presiden|perpres", "PERPRES"),
    (r"keputusan presiden|keppres", "KEPPRES"),
    (r"instruksi presiden|inpres", "INPRES"),
    (r"peraturan menteri keuangan|\bpmk\b", "PMK"),
    (r"keputusan menteri keuangan|\bkmk\b", "KMK"),
    (r"peraturan menteri perdagangan|permendag", "PERMENDAG"),
    (r"peraturan menteri perindustrian|permenperin", "PERMENPERIN"),
    (r"peraturan menteri ketenagakerjaan|permenaker", "PERMENAKER"),
    (r"peraturan menteri kesehatan|permenkes", "PERMENKES"),
    (r"peraturan menteri hukum dan hak asasi manusia|peraturan menteri hukum dan ham|permenkumham", "PERMENKUMHAM"),
    (r"peraturan menteri komunikasi dan (?:informatika|digital)|permenkominfo|permenkomdigi", "PERMENKOMINFO"),
    (r"peraturan menteri investasi(?:/kepala badan koordinasi penanaman modal)?|peraturan badan koordinasi penanaman modal|peraturan bkpm", "PERBKPM"),
    (r"peraturan (?:kepala )?badan pengawas obat dan makanan|peraturan bpom|perbpom", "PERBPOM"),
    (r"peraturan menteri hukum(?! dan)", "PERMENKUM"),
    (r"peraturan menteri imigrasi", "PERMENIMIPAS"),
    (r"peraturan menteri agraria", "PERMENATRBPN"),
    (r"peraturan menteri koordinator bidang perekonomian", "PERMENKOEKON"),
    (r"peraturan menteri lingkungan hidup(?! dan kehutanan)", "PERMENLH"),
    (r"peraturan badan penyelenggara jaminan produk halal|peraturan bpjph", "PERBPJPH"),
    (r"peraturan badan penyelenggara jaminan sosial kesehatan|peraturan bpjs kesehatan", "PERBPJSKES"),
    (r"peraturan (?:badan penyelenggara jaminan sosial|bpjs) ketenagakerjaan", "PERBPJSTK"),
    (r"peraturan otoritas jasa keuangan|peraturan ojk|pojk", "POJK"),
    (r"surat edaran otoritas jasa keuangan|surat edaran ojk|seojk", "SEOJK"),
    (r"peraturan bank indonesia|\bpbi\b", "PBI"),
    (r"peraturan direktur jenderal pajak|per[- ]?dirjen pajak", "PERDIRJENPAJAK"),
    (r"peraturan direktur jenderal bea dan cukai|perdirjen bea", "PERDIRJENBC"),
    (r"surat edaran", "SE"),
    # filed by BPK under these short names; without them a revocation that names the ministry in full finds no rule
    (r"peraturan menteri pertanian", "PERMENTAN"),
    (r"peraturan menteri kelautan dan perikanan", "PERMENKKP"),
    (r"peraturan menteri energi dan sumber daya mineral", "PERMENESDM"),
    (r"peraturan menteri perhubungan", "PERMENHUB"),
    (r"peraturan menteri lingkungan hidup dan kehutanan", "PERMENLHK"),
    (r"peraturan menteri kehutanan", "PERMENHUT"),
    (r"peraturan menteri usaha mikro", "PERMENUMKM"),
    (r"peraturan menteri koperasi dan usaha kecil", "PERMENKOPUKM"),
    (r"peraturan menteri sosial", "PERMENSOS"),
    (r"peraturan badan standardisasi nasional", "PERATURANBSN"),
    (r"peraturan komisi pengawas persaingan usaha", "PERATURANKPPU"),
    (r"peraturan kepala badan pengusahaan kawasan perdagangan bebas dan pelabuhan bebas batam", "PERKABPBATAM"),
]

_FORM_RE = [(re.compile(p, re.I), f) for p, f in FORM_NAMES]
# The same names with the spaces optional: text layers split words ("Peraturan Menteri Perdaga ngan").
_LOOSE_RE = [(re.compile(re.sub(r"[a-z]{3,}", lambda m: r"\s?".join(m[0]), p.split("|")[0]).replace(" ", r"\s+"), re.I), f)
             for p, f in FORM_NAMES if p.startswith("peraturan ") and "(" not in p.split("|")[0]]

BPK_SHORT = {  # "Bentuk Singkat" values seen on BPK -> our form
    "UU": "UU", "PERPU": "PERPPU", "PERPPU": "PERPPU", "PP": "PP", "PERPRES": "PERPRES",
    "KEPPRES": "KEPPRES", "INPRES": "INPRES", "PMK": "PMK", "KMK": "KMK",
    "PERMENDAG": "PERMENDAG", "PERMENPERIN": "PERMENPERIN", "PERMENAKER": "PERMENAKER",
    "PERMENKES": "PERMENKES", "POJK": "POJK", "PBI": "PBI",
    "PERMENATR/KEPALABPN": "PERMENATRBPN", "PERMENKOPEREKONOMIAN": "PERMENKOEKON", "PERMENLH/BPLH": "PERMENLH",
}


def form_from_text(text):
    t = (text or "").strip()
    up = t.upper().replace(" ", "")
    if up in BPK_SHORT:
        return BPK_SHORT[up]
    for rx, form in _FORM_RE + _LOOSE_RE:
        if rx.search(t):
            return form
    return re.sub(r"[^A-Z]", "", t.upper())[:16] or "OTHER"


def number_int(number_raw):
    m = re.match(r"\s*(\d+)", number_raw or "")
    return str(int(m.group(1))) if m else re.sub(r"\W+", "", number_raw or "")


def make_id(form, year, number_raw):
    return f"{form}-{year}-{number_int(number_raw)}"


# Citations inside text: "Peraturan Menteri Keuangan Nomor 67 Tahun 2024",
# "PMK No. 119/PMK.07/2021", "Undang-Undang Nomor 6 Tahun 2023".
CITE = re.compile(
    r"(?P<form>undang[- ]undang|peraturan pemerintah pengganti undang[- ]undang|peraturan pemerintah|"
    r"peraturan presiden|keputusan presiden|peraturan menteri [a-z ,/]+?|peraturan (?:kepala )?badan [a-z ,/]+?|"
    r"peraturan bpom|peraturan ojk|peraturan komisi [a-z ]+?|peraturan otoritas jasa keuangan|peraturan bank indonesia|"
    r"\b(?:uu|pp|perpres|pmk|permendag|permenperin|permenaker|permenkes|pojk|pbi|perppu)\b)"
    r"(?:\s+republik\s+indonesia)?\s*(?:\([A-Za-z]+\)\s*)?(?:nomor|no\.?)\s*:?\s*(?:PM\s+)?"
    r"(?P<num>\d+[A-Z]?(?:/[A-Z0-9.\-]+)*)"
    r"(?:\s*tahun\s*(?P<year>\d{4}))?",
    re.I,
)


# Text layers split words at random ("Peratur an Menteri Keuanga n Nomor"); these are the ones a citation needs whole.
_WORDS = ("Peraturan Menteri Pemerintah Presiden Badan Otoritas Jasa Keuangan Keputusan Undang Nomor Tahun tentang "
          "dicabut dinyatakan tidak berlaku").split()
_SPLIT = [(re.compile(r"\b" + r"\s?".join(w) + r"\b"), w) for w in _WORDS]
_OCR_DIGITS = str.maketrans("OoIlL", "00111")
_YEAR = re.compile(r"\b(Tahun)\s*((?:[0-9OoIlL]\s?){3}[0-9OoIlL])(?![0-9A-Za-z])")
_NUM = re.compile(r"\b(Nomor)\s*([0-9OoIlL](?:\s?[0-9OoIlL]){0,4})\s+(?=Tahun\s*(?:19|20)\d\d\b)")
_OLD_NUM = re.compile(r"\b(Nomor)\s*:?\s*(\d+\s*/\s*[A-Z][A-Z0-9.\-/\s]{1,40}?/\s*(?:19|20)\d\d)\b")


def mend(text):
    """Rejoin split words and numbers, and read as digits the letters OCR puts in them: "Nomor 1 3 Tahun 2O2l" is
    13/2021, "Nomor 69 / M -DAG/ PER/ 10/ 2012" is 69/M-DAG/PER/10/2012."""
    for rx, word in _SPLIT:
        text = rx.sub(word, text)

    def digits(m):
        d = re.sub(r"\s", "", m[2]).translate(_OCR_DIGITS)
        return m[0] if m[1] == "Tahun" and not d.startswith(("19", "20")) else f"{m[1]} {int(d) if m[1] == 'Nomor' else d}" + (
            " " if m[1] == "Nomor" else "")
    text = re.sub(r"\bUndang\s*-?\s*Undang\b", "Undang-Undang", text)
    text = _NUM.sub(digits, _YEAR.sub(digits, text))
    return _OLD_NUM.sub(lambda m: f"{m[1]} " + re.sub(r"\s", "", m[2]), text)


def citations(text):
    """(id, position) of each rule a text cites, in order, once each."""
    seen = {}
    for m in CITE.finditer(text or ""):
        num, year = m.group("num"), m.group("year")
        if not year:
            ym = re.search(r"/(\d{4})$", num)
            if not ym:
                continue
            year = ym.group(1)
        form = form_from_text(m.group("form"))
        if form == "PBI" and "/" not in num:  # "7 Tahun 2023" is unique; "20/4/PBI/2018" counts from the 20th year
            form = "PERATURANBI"
        seen.setdefault(make_id(form, year, num), m.start())
    return list(seen.items())


def extract_citations(text):
    return [i for i, _ in citations(text)]


if __name__ == "__main__":
    assert make_id("PMK", 2022, "204/PMK.07/2022") == "PMK-2022-204"
    assert extract_citations("Peraturan Menteri Keuangan Nomor 67 Tahun 2024 dan PMK No. 119/PMK.07/2021") == [
        "PMK-2024-67", "PMK-2021-119"]
    assert extract_citations("Undang-Undang Nomor 6 Tahun 2023 tentang Penetapan Perppu") == ["UU-2023-6"]
    assert extract_citations("Peraturan Otoritas Jasa Keuangan Republik Indonesia Nomor 46/POJK.05/2020") == ["POJK-2020-46"]
    assert citations("ketentuan Pasal 6 Peraturan Menteri Keuangan Nomor 5 Tahun 2020") == [("PMK-2020-5", 18)]
    assert extract_citations(mend("Peratur an Menteri Keuanga n No mor 65 Tahun 2024")) == ["PMK-2024-65"]
    assert extract_citations("Peraturan Menteri Perdaga ngan Nomor 1 Tahun 2026") == ["PERMENDAG-2026-1"]
    for torn, whole in (("Peraturan Presiden Nomor lI7 Tahun 2O22 tentang", "PERPRES-2022-117"),
                        ("Peraturan Pemerintah Nomor 81 Tahun 20 19 tentang", "PP-2019-81"),
                        ("Peraturan Menteri Perdagangan Nomor 69 / M -DAG/ PER/ 10/ 2012 tentang", "PERMENDAG-2012-69"),
                        ("UndangUndang Nomor I Tahun L995 tentang", "UU-1995-1"),
                        ("Peraturan Kepala Badan Pengawas Obat dan Makanan Nomor 2 2 Tahun 2017 tentang", "PERBPOM-2017-22"),
                        ("Peraturan Menteri Perhubungan Nomor PM 20 Tahun 2019 tentang", "PERMENHUB-2019-20")):
        assert extract_citations(mend(torn)) == [whole], (torn, mend(torn))
    assert mend("Tahun 2020 Nomor 176 tentang") == "Tahun 2020 Nomor 176 tentang"
    assert extract_citations("Peraturan Menteri Pertanian Nomor 31/Permentan/PP.130/8/2017 tentang Kelas Mutu Beras") == ["PERMENTAN-2017-31"]
    assert extract_citations("Peraturan Menteri Lingkungan Hidup dan Kehutanan Nomor 8 Tahun 2021") == ["PERMENLHK-2021-8"]
    assert extract_citations("Peraturan Bank Indonesia Nomor 7 Tahun 2023, Peraturan Bank Indonesia Nomor 20/4/PBI/2018") == [
        "PERATURANBI-2023-7", "PBI-2018-20"]
    print("normalize ok")
