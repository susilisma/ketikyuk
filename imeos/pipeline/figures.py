"""Numbers a scan misread. Figures are put right by the words the rule prints behind them: "60% (enam persen)" is 6%,
"Rp1O.OOO.OOO,OO (sepuluh juta rupiah)" Rp10.000.000,00 and "3OO (tiga ratus)" 300. Paragraph numbers by their row:
"(21" between (1) and (3) is (2), as is "ayat (21,".

Only characters that a scan takes for one another change, and amounts that no printer would set ("Rp10.000.C00.000,00").
A figure that differs from its words in any other way stays as it is: that can be a slip in the rule itself.
"""
import re
from collections import Counter
from functools import lru_cache

_ONES = {w: str(n) for n, w in enumerate("nol satu dua tiga empat lima enam tujuh delapan sembilan".split())}
_BIG = {"ribu": 10**3, "juta": 10**6, "miliar": 10**9, "milyar": 10**9, "triliun": 10**12}
_WORD = "|".join([*_ONES, "se(?=puluh|belas|ratus|ribu|juta)", "puluh", "belas", "ratus", *_BIG, "koma"])
# the characters a scan prints for a digit (0 as O, 1 as l, 3 as g ...)
_LOOKS = {"0": "0OoQUDC", "1": "1IlLi!|tJ", "2": "2Zz", "3": "3g", "4": "4Aa", "5": "5Ss", "6": "6bG", "7": "7T", "8": "8BSg", "9": "9gq"}
# ... and for the percent sign: "o/o", "olo", "%o", "0%", "Vo", "oh", "90", "26", also one digit, "52 (lima persen)"; seen: 2, 5, 6, 9
_PERCENT = r"(?:[0oO]?\s?%\s?[0oO]?|[0oO%]{0,2}\s?/\s?[0oO]{1,2}|(?!\d[.,]?\s*$)[^\s%(),.]{1,4}|[2569]|)[.,]?"
_BRACKET = re.compile(r"[(\[]\s*([a-z][a-z\s]{2,140}?)\s*(rupiah|persen|perse(?=ri\s*\)|r\s*\)|m\s*\))\w+|per\s*seratus|per\s*mil+)?\s*(?:[)\]]|(?:(?<=persen)|(?<=rupiah))[jJ|}1l](?!\w))", re.I)
# "6 lenam)", "7 ftujuh)", "20% {dua puluh persen)": the opening bracket read as a letter
_OPENED = re.compile(r"(?<=[\w%])(\s+)(?!tempat\b)[{ftlI#|]\s?((?:satu|dua|tiga|empat|lima|enam|tujuh|delapan|sembilan|sepuluh|sebelas|seratus|seribu)\b[a-z\s]{0,140}?)\s?[)}]")
# no words behind them, but nothing else they can be: "Rpl0.OOO,OO", "7,5o/o" (not "%o", which can be a per mille sign)
_AMOUNT = re.compile(r"\b(Rp\.?\s?)(?=\S*[\d.,])([\dOoQlIiSL][\dOoQlIiSL.,]*[\dOoQlISL])(?![A-Za-z])")
_SHARE = re.compile(r"(?<![\w.,/])(?=\S*[\d,])([\dOolISL](?:[\dOolISL.,]*[\dOolISL])?)"
                    r"\s?(?:[oO0]/[oO0]|olo|[YV]o|oh|'/o|(?<=[.,]\d)yo|(?<=[.,]\d\d)yo)(?!\w|[.,/]\d)")
_DIGITS = str.maketrans("OoQlIiSL", "00011151")
_RUPIAH = re.compile(r"(Rp\.?\s?)(\S{4,30}?)([.,]\s?[0OoQ]{2}|,-)?\s*$")
# "eselon I (satu)" is a Roman number
_ROMAN = re.compile(r"\b(?:golongan|eselon|tingkat|kelas|strata|semester|triwulan|tahap|kategori|tipe|bab|pasal|lampiran|kelompok|jenjang|"
                    r"wilayah|zona|seri|buku|bagian|daerah|kuartal|level|lapis|rumah\s+sakit)\s+[IVXLi]+\s*$", re.I)


@lru_cache(None)
def in_words(words):
    """("1500", "25") for "seribu lima ratus koma dua lima": the digits before and after the comma. None for other words."""
    s = re.sub(r"\s+", "", words.lower()).replace("rn", "m")  # "ernpat"
    if not re.fullmatch(f"(?:{_WORD})+", s):
        return None

    def number(ws):
        if len(ws) > 1 and all(w in _ONES for w in ws):
            return None  # "delapan sembilan nol tiga": a code read digit by digit
        total = part = one = 0
        for w in ws:
            if w in _ONES or w == "se":
                one = int(_ONES.get(w, 1))
            elif w == "belas":
                part, one = part + 10 + one, 0
            elif w in ("puluh", "ratus"):
                part, one = part + one * (10 if w == "puluh" else 100), 0
            else:
                total, part, one = total + (part + one) * _BIG[w], 0, 0
        return str(total + part + one)
    whole, _, after = " ".join(re.findall(_WORD, s)).partition("koma")
    n = number(whole.split()) if whole.split() and "koma" not in after else None
    rest, zeros = after.split(), ""
    while len(rest) > 1 and rest[0] == "nol":  # "nol koma nol tujuh puluh lima" is 0,075
        rest, zeros = rest[1:], zeros + "0"
    dec = "" if not rest else "".join(map(_ONES.get, rest)) if all(w in _ONES for w in rest) else number(rest)
    dec = dec and zeros + dec
    return (n, dec) if n is not None and dec is not None and bool(rest) == ("koma" in s) else None


_SPELT = [*_ONES, "puluh", "belas", "ratus", *_BIG, "koma", "sepuluh", "sebelas", "seratus", "seribu"]


@lru_cache(None)
def _spelt(word):
    """The number word that stands one misread letter away, two in a long one: "sembilau", "Iima", "tqiuh"."""
    word = word.replace("rn", "m").replace("q", "u")
    if word in _SPELT:
        return word
    near = [w for w in _SPELT if len(w) > 3 and far_apart(word, w) <= (2 if len(w) > 6 else 1)]
    return near[0] if len(near) == 1 and word != "lama" else None


def _said(b):
    """What the words in the bracket say, ((digits, digits after the comma), unit), or None."""
    unit = re.sub(r"\s+", "", (b[2] or "").lower())
    unit = "persen" if unit.startswith("perse") else "permil" if unit.startswith("permil") else unit
    if v := in_words(b[1]):
        return v, unit
    words = b[1].lower().split()
    if not unit and len(words) > 1:  # "(tiga rniliar ruprah)"
        unit = next((u for u in ("rupiah", "persen") if far_apart(words[-1], u) <= 2), "")
        words = words[:-1] if unit else words
    spelt = [_spelt(w) for w in words]
    v = in_words(" ".join(spelt)) if all(spelt) else None
    return (v, unit) if v else None


def _spoilt(before, n):
    """An amount that can only be misread, not a slip of the rule: a letter or a mark stands among its digits,
    "Rp10.000.C00.000,00", or a single 6, 8 or 9 among the zeros, "Rp100.900.000,00 (seratus juta rupiah)"."""
    m = _RUPIAH.search(before)
    if not m or len(n) < 4:
        return None
    digits = re.sub(r"[.,]", "", m[2]).translate(_DIGITS).translate(str.maketrans("CUDa", "0004"))
    if re.search(r"[^\d.,]", m[2]):  # one digit more or less is another amount: "RpS50.000.000"
        return m if far_apart(digits, n) <= 2 and (len(digits) == len(n) or not digits.isdigit()) else None
    odd = [i for i in range(min(len(digits), len(n))) if digits[i] != n[i]]
    return m if len(digits) == len(n) and len(odd) == 1 and digits[odd[0]] in "689" and (
        n[odd[0]] == digits[odd[0] - 1] == "0" == (digits[odd[0] + 1:] or "0")[0]) else None


@lru_cache(None)
def _printed(n, dec, unit):
    """What a scan can make of the figure `n`,`dec` at the end of the text before the bracket."""
    row = lambda ds, between: between.join(f"[{re.escape(_LOOKS[d])}]" for d in ds)
    tail = rf"\s?[,.]\s?{row(dec, '')}" if dec else r"(?P<cents>\s?[,.]\s?(?:[0OoQ]{1,3}|[-\u2013\u2014]+))?"
    return re.compile(rf"(?<![\w.,/])(?P<rp>Rp\.?\s*)?(?P<n>{row(n, r'(?:\s?[.,]\s?|\s?)')}){tail}"
                      rf"(?P<pc>\s?{_PERCENT if unit else ''})\s*$" if unit != "rupiah" else
                      rf"(?P<rp>Rp\.?\s*)(?P<n>{row(n, r'(?:\s?[.,]\s?|\s?)')}){tail}(?P<pc>)\s*$")


def _right(m, n, dec, unit):
    """The figure as the rule prints it."""
    grouped = f"{int(n):,}".replace(",", ".")
    cents = m.groupdict().get("cents") or ""
    out = grouped if m["rp"] or re.search(r"\d[.,]\d|[.,]", m["n"]) else n
    out += f",{dec}" if dec else re.sub(r"[0OoQ]", "0", re.sub(r"\s", "", cents)).replace(".", ",")
    return (m["rp"] or "") + out + {"persen": "%", "permil": "\u2030"}.get(unit, "")


_BLURRED = re.compile(r"(?<![\w.,/%])(\d{2,4})(?=\s?[^\s%\d]?\s?$)")


def repair(text, log=None):
    text = re.sub(r"\b([Hh]uruf)([a-z]|[A-Z]{1,2})\b(?![ \t][a-z]\b)", r"\1 \2", text)  # "hurufd", "HurufFF"
    text = _OPENED.sub(lambda m: f"{m[1]}({m[2]})" if _said(_BRACKET.fullmatch(f"({m[2]})") or [0, "x", ""]) else m[0], text)
    out, at = [], 0
    for b in _BRACKET.finditer(text):
        v, unit = _said(b) or (None, "")
        if not v:
            continue
        before = text[max(at, b.start() - 48):b.start()]
        m = _printed(*v, unit).search(before)
        spoilt = not m and unit == "rupiah" and not v[1] and _spoilt(before, v[0])
        if spoilt:
            right = f"{spoilt[1]}{int(v[0]):,}".replace(",", ".") + ({"": "", ",-": ",-"}.get(spoilt[3] or "", ",00"))
            start = b.start() - len(before) + spoilt.start()
            out += [text[at:start], right, " "]
            at = b.start()
            if log is not None:
                log.append((spoilt[0].strip(), right, re.sub(r"\s+", " ", b[0])))
            continue
        blur = not m and unit == "persen" and not v[1] and _BLURRED.search(before)
        if blur and v[0] in (blur[1][:-1], blur[1][:-2]) and not _ROMAN.search(before):
            # "38 (tiga persen)", "309 f(tiga puluh persen)": no sign where one is always printed, it was read as a digit
            start = b.start() - len(before) + blur.start()
            out += [text[at:start], f"{v[0]}% "]
            at = b.start()
            if log is not None:
                log.append((before[blur.start():].strip(), f"{v[0]}%", re.sub(r"\s+", " ", b[0])))
            continue
        if not m or _ROMAN.search(before) or not unit and re.fullmatch(r"[IVX]{2,}|a", m["n"]):
            continue
        right, was = _right(m, *v, unit), m[0].rstrip()
        # printed so: nothing but digits in one piece, and a sign that is sound
        figure = re.sub(r"^Rp\.?\s*", "", was)
        if was == right or unit != "permil" and re.fullmatch(r"\d[\d.,]*" + (r"\s?%[.,]?" if unit == "persen" else r"(?:-|[-\u2013\u2014]+)?"), figure) and (
                re.sub(r"\D", "", figure) == re.sub(r"\D", "", right) and not (unit == "rupiah" and re.search(r",\d{3}", figure))):
            continue
        start = b.start() - len(before) + m.start()
        out += [text[at:start], right, text[start + len(was):b.start()]]
        at = b.start()
        if log is not None:
            log.append((was, right, re.sub(r"\s+", " ", b[0])))

    def plain(m, figure, sign=""):
        words = _BRACKET.match(m.string, m.end() + len(re.match(r"\s*", m.string[m.end():m.end() + 9])[0]))
        if words and _said(words) or not sign and not re.search(r"[A-Za-z]", figure):
            return m[0]  # its words say something else, or there is nothing to put right
        figure = figure.translate(_DIGITS)
        if not sign:
            figure = re.sub(r",(?=\d{3}(?:[.,]|$))", ".", figure)
            if not re.fullmatch(r"\d{1,3}(?:\.\d{3})*(?:,\d\d)?", figure):
                return m[0]  # "Rp. 5S00.000.000": more is wrong than one letter
        right = m[0][:m.start(m.lastindex) - m.start()] + figure + sign
        if log is not None:
            log.append((m[0], right, "without words"))
        return right
    text = _AMOUNT.sub(lambda m: plain(m, m[2]), "".join(out) + text[at:])
    return _SHARE.sub(lambda m: plain(m, m[1], "%"), text)


# In the headings of articles, where their order settles the number, O stood for 0 in 446 of 450 cases, l, I and L for 1 in
# all 128 and T for 7 in all 101 (December 2026).
_READ = str.maketrans("OoIlLtT", "0011117")
_MONTH = r"(?:Januari|Februari|Pebruari|Maret|April|Mei|Juni|Juli|Agustus|September|Oktober|November|Nopember|Desember)"
_ARTICLE = re.compile(r"\b([Pp]asal|PASAL)(\s+|(?=[\dT]))(?:(\d \d{1,2}|\d\d \d)(?=,? (?:ayat|huruf|angka|dan|atau|dan/atau|sampai)\b|[,.;]\s)"
                      r"|((?=[OIlLT]*\d|[lL]O|[lL][lLIOT] (?:ayat|huruf)\b)[\dOoIlLtT]{1,4}[A-Z]{0,2}))(?!\w)")
_POINT = re.compile(r"\b([Aa]ngka)\s*((?=[OoIlLtT]*\d|[lL]O)[\dOoIlLtT]{1,4})(?!\w)")
_YEAR = re.compile(rf"\b((?:[Tt]ahun|TAHUN|Anggaran|Pajak|{_MONTH})\s+)([12lILtT]\s?[09OoQ]\s?[\dOoIlLtT]\s?[\dOoIlLtT])(?!\w|[.,]\d)", re.I)
_YEAR_ALONE = re.compile(r"(?<![\w.,'])(2[Oo][\dOoIlLtT]{2}|20[IlL]\d|[lIL]9[\dO]{2}|19\dO)(?![\w'\u2019]|[.,]\d)")
_NUMBER = re.compile(r"\b(Nomor|NOMOR)(\s*)((?=[OIlL]*\d)[\dOoIlLT]{1,4}|(?:[IlL][OoIlLT]{0,2}|T[IlLO])(?=\s+(?:Tahun|TAHUN)\s+(?:19|20)\d\d))(?=\s|[,;.)](?!\d)|/[A-Z]{2})")
_FORM_NUMBER = re.compile(r"\b((?:PMK|POJK|KMK|SEOJK)\.)([\dOoIlL]{2,3})(?=\s?/)")
_DAY = re.compile(rf"(?<![\w.,/])([\dOIlL]{{1,2}})(?=\s*{_MONTH}\s+[12]\S{{3}}\b)")
_THOUSANDS = re.compile(r"(?<![\w.,/])(\d[\dOo]{0,2}(?:\.[\dOo]{3})+(?:,[\dOo]{2})?)(?!\w|[.,]\d)")
_WITH_O = re.compile(r"(?<![\w.,/\-'\])])(?<![A-Z\])]\s)(?<!\b[A-Z][a-z]\s)([1-9][\dO]*)(?![\w/'\u2019\"\]]|[.,][\dO])")  # not "Fe 2O3"


# "Limbah 83", "Limbah B2", "nonB5": hazardous waste (bahan berbahaya dan beracun), of which there is only one abbreviation
_B3 = re.compile(r"\b((?:[Ll]imbah|LIMBAH)\s+(?:[Nn]on\s?-?\s?)?|[Nn]on\s?-?\s?(?=B)|disingkat\s+)(?:B(?:[25S]|[235][2358])|[85]3|(?:R|RB|E|b)3)(?![\w.,]*\d)\b")


def article_names(text):
    """The articles with a letter that a text names, "14H" and the like: beside it "Pasal 14I" is one too, not 141."""
    return {f"{n.translate(_READ)}{c}" for n, c in re.findall(r"\b[Pp]asal\s*([\dOoIlL]{1,4})([A-Z])\b", text)}


def cited_articles(text):
    return {int(n) for n in re.findall(r"\b[Pp]asal\s*(\d{1,4})\b", text)}


def _named(token, names, mentioned, constitution):
    """"402" for "4O2", "90A" for "9OA"; "14I" stays where 14H or 14J is an article as well."""
    m = re.fullmatch(r"([\dOoIlLtT]+)([A-Z]{0,2})", token)
    if not m:
        return token
    body, letters = m[1], m[2]
    if not letters and len(body) > 1 and body[-1] in "OILT":
        n, c = body[:-1].translate(_READ), body[-1]
        if n + c in names and {n + chr(ord(c) - 1), n + chr(ord(c) + 1)} & names:
            return n + c
        right = int(body.translate(_READ))
        if c in "ILT" and right > 99 and (constitution or not {right - 1, right, right + 1} & mentioned):
            return token  # nothing near that number is cited here: "Pasal 28I" of the Constitution, or a letter of another kind
    return body.translate(_READ) + letters


def numbers(text, names=None, mentioned=None, headings=False, log=None):
    """Letters a scan put into the numbers of articles, points, rules, years and days: "Pasal 4O2", "Nomor L7 Tahun 20L4",
    "17 Oktober 2O 19". A line that is nothing but "Pasal 1O" is left to split_articles unless `headings` is set."""
    names = article_names(text) if names is None else names
    mentioned = cited_articles(text) if mentioned is None else mentioned

    def put(m, right):
        if log is not None and right != m[0]:
            log.append((m[0], right, re.sub(r"\s+", " ", m.string[max(0, m.start() - 40):m.end() + 40])))
        return right

    def article(m):
        if not headings and re.search(r"(?:^|\n)\s*$", m.string[max(0, m.start() - 6):m.start()]) and re.match(r"\s*(?:\n|$)", m.string[m.end():m.end() + 6]):
            return m[0]
        constitution = re.match(r"[^.;]{0,90}?Undang-?\s?Undang\s+Dasar", m.string[m.end():m.end() + 130])
        return put(m, m[1] + (m[2] or " ") + (m[3].replace(" ", "") if m[3] else _named(m[4], names, mentioned, constitution)))

    def year(m, before, token):
        y = re.sub(r"\s", "", token).replace("Q", "0").translate(_READ)
        return put(m, before + y) if y.isdigit() and 1945 <= int(y) <= 2060 else m[0]

    def rule(m):
        n = m[3]
        if re.fullmatch(r"\d{3}[Il]", n) and not re.match(r"\s+(?:Tahun|TAHUN)\b", m.string[m.end():m.end() + 9]):
            return m[0]  # "Nomor 573l" is as a rule the closing bracket
        return put(m, m[1] + (m[2] or " ") + n.translate(_READ))

    def day(m):
        n = m[1].translate(_READ)
        alone = m[1] in ("I", "L") and not re.search(r"\b(?:tanggal|sejak|sebelum|sampai\s+dengan|hingga)\s*$", m.string[max(0, m.start() - 20):m.start()], re.I)
        return put(m, n) if 1 <= int(n) <= 31 and not alone else m[0]

    def with_o(m):
        around = m.string[max(0, m.start() - 1):m.end() + 1]
        if ("O" not in m[1] or around[:1] == "(" and around[-1:] == ")" or re.fullmatch(r"\d\dO", m[1]) and re.match(r"\.\s", m.string[m.end():m.end() + 2])
                or re.search(r"\b[Pp]asal\s+$", m.string[max(0, m.start() - 9):m.start()])):
            return m[0]  # "ayat (6O)" is 6, "10O. Penilaian" 10; "Pasal 69O" follows 69N, or is a heading
        return put(m, m[1].replace("O", "0"))
    if re.search(r"(?i)berbahaya\s+dan\s+beracun", text) and len(re.findall(r"(?i)\blimbah\s+B3\b", text)) > 2:
        text = _B3.sub(lambda m: put(m, f"{m[1]}B3"), text)
    text = _ARTICLE.sub(article, text)
    text = _POINT.sub(lambda m: put(m, f"{m[1]} {m[2].translate(_READ)}") if not m[2].isdigit() else m[0], text)
    text = _YEAR.sub(lambda m: year(m, m[1], m[2]), text)
    text = _YEAR_ALONE.sub(lambda m: year(m, "", m[1]), text)
    text = _NUMBER.sub(rule, text)
    text = _FORM_NUMBER.sub(lambda m: put(m, m[1] + m[2].translate(_READ)), text)
    text = _DAY.sub(day, text)
    text = _THOUSANDS.sub(lambda m: put(m, re.sub("[Oo]", "0", m[1])) if not re.search(r"\d\do$", m[1]) else m[0], text)
    return _WITH_O.sub(with_o, text)


_FIGURE = re.compile(r"(?<![\w.,/])((?:R\S{0,2}\.?\s?)?\d[\d.,]*\s?%?)\s*[^\s\d]?\s*$")
_STATE_GAZETTE = re.compile(r"(Republik\s+Indonesia\s+Nomor\s+)(\d{4,6})\b")


def _pairs(text):
    """(start and end of the figure, the figure, what the words behind it say) for every "75% (tujuh puluh lima persen)"."""
    at = 0
    for b in _BRACKET.finditer(text):
        said, begin = _said(b), max(at, b.start() - 48)
        at = b.end()
        if said and (m := _FIGURE.search(text[begin:b.start()])):
            yield begin + m.start(1), begin + m.start(1) + len(m[1].rstrip()), m[1].strip(), said


def _agrees(figure, v, unit):
    whole, _, dec = re.sub(r"[^\d,]", "", figure).partition(",")
    return whole == v[0] and (dec.rstrip("0") == v[1].rstrip("0") or not v[1] and dec == "00") and ("%" in figure) == (unit == "persen")


_SMALL_L = re.compile(r"\bl(zin|tem|uran|[bdhjkmnstz][a-z]{3,})\b")


def capital_i(text, elsewhere=""):
    """"lzin", "lndonesia", "luran": a capital I read as a small l, where the text has the word in another place."""
    if not _SMALL_L.search(text):
        return text
    words = {w.lower() for w in re.findall(r"\b[Ii][a-z]{3,}\b", text + elsewhere)}
    return _SMALL_L.sub(lambda m: f"I{m[1]}" if f"i{m[1]}" in words else m[0], text)


def _words(text, layer, log=None):
    """A word only the picture has, "Turan", is the one the layer has between the same neighbours, "Iuran", where the
    picture knows that word from another place. The layer's own misreadings ("Keda" for Kerja) are in no picture."""
    text, layer = capital_i(text, layer), capital_i(layer, text)
    for least in (1, 2):  # the second time past single letters: the I I of "Pasal I I", the s of "(s)"
        text = _beside(text, layer, least, log)
    return text


# the picture is right, and the layer has the other one in that place or beside the same words: "batuan meliputi agat, andesit"
_BOTH_WORDS = {("agat", "agar"), ("penyedia", "penyediaan"), ("menegakkan", "penegakan"), ("karakteristik", "karaktcristik")}


def _beside(text, layer, least, log):
    split = lambda t: [(m[0], m.start(), m.end()) for m in re.finditer(r"[^\W\d_]{%d,}" % least, t)]
    there, words = split(layer), split(text)
    known, read = {w.lower() for w, *_ in there}, Counter(w.lower() for w, *_ in words)
    between = {}
    for (a, _, before), (v, start, end), (b, behind, _) in zip(there, there[1:], there[2:]):
        # not a word the layer has in two pieces: "m elakukan", "dimaksu d"
        if not re.search(r"\b[^\W\d_][ \t]*\Z", layer[before:start]) and not re.match(r"[ \t]*[^\W\d_]\b", layer[end:behind]):
            between.setdefault((a.lower(), b.lower()), set()).add(v)
    out, at = [], 0
    for (a, *_), (w, start, end), (b, *_) in zip(words, words[1:], words[2:]):
        if len(w) < 4 or w.lower() in known or re.fullmatch(r"[IVXLC]+", w):
            continue
        near = {v.lower(): v for v in between.get((a.lower(), b.lower()), ()) if len(v) > 3 and read[v.lower()] and far_apart(w, v) <= 1 + (len(w) > 7)
                and (w.lower(), v.lower()) not in _BOTH_WORDS}
        if len(near) == 1:
            right = min(near.values())
            if w.lower() == "di" + right.lower():  # "diprovinsi"
                right = f"{w[:2]} {right}"
            elif len(w) <= len(right) and w[0].lower() == right[0].lower():
                right = w[0] + right[1:]
            out += [text[at:start], right]
            at = end
            if log is not None:
                log.append((w, right, "word"))
    return "".join(out) + text[at:]


def settle(text, layer, log=None):
    """A page read from its picture, held against its own text layer, which another program read. Where a figure and the
    words behind it disagree ("20 (sembilan puluh)"), the figure the layer has before the same words is taken: as a rule
    the one the words name, but also a slip that is printed so ("30% (tiga puluh satu persen)")."""
    text, layer = numbers(_words(repair(text), layer, log)), numbers(repair(layer))
    known = {}
    for _, _, figure, key in _pairs(layer):
        if re.fullmatch(r"(?:Rp\.?\s?)?\d{1,3}(?:\.\d{3})+(?:,\d\d)?|\d+(?:,\d+)?\s?%?", figure) and ("%" in figure) == (key[1] == "persen"):
            known.setdefault(key, []).append(re.sub(r"\s+", "", figure))
    out, at = [], 0
    for start, end, figure, key in _pairs(text):
        there = known.get(key, [])
        if _agrees(figure, *key) or not there or re.sub(r"\s+", "", figure) in there:
            continue
        best = max(set(there), key=there.count)
        read, right = re.sub(r"\D", "", figure), re.sub(r"\D", "", best)
        if there.count(best) >= 0.7 * len(there) and (_agrees(best, *key) or any(  # the percent sign can be the last two digits: "3090"
                far_apart(read[:len(read) - cut], right) <= 1 for cut in ((0, 1, 2) if key[1] == "persen" and "%" not in figure else (0,)))):
            out += [text[at:start], best]
            at = end
            if log is not None:
                log.append((figure, best, key))
    text = "".join(out) + text[at:]
    # numbers of the State Gazette have no words: "Nomor 68506" for the layer's 6856
    there = {m[2] for m in _STATE_GAZETTE.finditer(layer)}

    def gazette(m):
        near = [n for n in there if len(n) == 4 and len(m[2]) == 5 and far_apart(n, m[2]) == 1]
        if m[2] in there or len(near) != 1:
            return m[0]
        if log is not None:
            log.append((m[2], near[0], "Nomor"))
        return m[1] + near[0]
    text = _STATE_GAZETTE.sub(gazette, text)
    # references: "ayat (l1)", "ayat (9)" where the layer has ayat (1), ayat (5) between the same words
    beside = lambda t, m: (tuple(re.findall(r"[a-z]{3,}", t[max(0, m.start() - 90):m.start()].lower())[-6:]), tuple(re.findall(r"[a-z]{3,}", t[m.end():m.end() + 60].lower())[:3]))
    # in a list, "Pasal 26 ayat (1) dan ayat (9), Pasal 52", the words are the same everywhere: the numbers around it
    amid = lambda t, m: (tuple(re.findall(r"\d+[A-Z]?", t[max(0, m.start() - 60):m.start()])[-3:]), tuple(re.findall(r"\d+[A-Z]?", t[m.end():m.end() + 40])[:1]))
    named, listed, plain = {}, {}, "\n".join(_references(layer))
    for m in re.finditer(r"\bayat\s*\((\d{1,2}[a-e]?)\)", plain):
        named.setdefault(beside(plain, m), set()).add(m[1])
        listed.setdefault(amid(plain, m), set()).add(m[1])

    def reference(m):
        there = named.get(beside(text, m), ())
        if m[2] == "9" and there != {"5"} and len(amid(text, m)[0]) == 3:
            there = listed.get(amid(text, m), ())
        if len(there) != 1 or m[2] == "9" and there != {"5"} or "\u2026" in m[0]:
            return m[0]
        if log is not None:
            log.append((m[0], f"ayat ({min(there)})", "beside"))
        return f"{m[1]}({min(there)})"
    text = re.sub(r"\b(ayat\s*)(?!\(\d{1,2}[a-e]?\)(?<!\(9\)))(?=[^\w\s]|\w{0,3}\))(?:\(?([\w|!]{1,3})\)?|\([^\w\s()]{0,2}\))(?=[\s,.;:])", reference, text)
    # "Pasal 211" for Pasal 21, "Pasal 281" for 28I, "Pasal o6" for 56: the number the layer has in that place. A last 1 is read twice
    # so often that "Pasal 111" is checked even where the text has such an article; "Tahun 20235" is 2023
    names, cited = set(re.findall(r"(?m)^\s*Pasal\s+(\d+[A-Z]{0,2})\s*$", text)), {}
    squeeze = lambda t: re.sub(r"[\W_]+", "", t).lower()
    around = lambda t, m: squeeze(t[max(0, m.start() - 80):m.start()])[-50:] + "|" + squeeze(t[m.end():m.end() + 40])[:20]
    for m in re.finditer(r"\bPasal\s+(\d+[A-Z]{0,2})\b", plain):
        cited.setdefault(m[1], []).append(around(plain, m))

    def fits(n, token):
        if not re.fullmatch(r"\d+[A-R]?", token):  # "o6", "5S"
            return far_apart(n, token) == 1 and n in names
        if token[-1] in "1I" and n == token.rstrip("1I") + "I":  # "281", "281I"
            return token not in names
        return n in names and (n == token[:-1] and token.endswith("11") or token not in names and n in {token[:i] + token[i + 1:] for i in range(len(token))})

    def article(m):
        token, here = m[2], around(text, m)
        if token in names and not token.endswith("11") or re.search(r"\n\s*$", text[max(0, m.start() - 9):m.start()]) and re.match(r"\s*\n", text[m.end():m.end() + 9]):
            return m[0]
        # not where the layer has "Pasal 6 8": its number goes on behind the 6
        near = {n: min([far_apart(c, here) for c in there if n == token or not c.partition("|")[2].startswith(token[len(n):] or "-")] or [99])
                for n, there in cited.items() if n == token or fits(n, token)}
        right = min(near, key=near.get, default=token)
        if right == token or near[right] > 20 or near.get(token, 99) <= near[right] + 5:
            return m[0]
        if log is not None:
            log.append((m[0], f"Pasal {right}", "article", near, here))
        return f"{m[1]}{right}"
    text = re.sub(r"\b(Pasal\s+(\d+))1(\s+diubah,?\s+sehingga\s+Pasal\s+\2\s+berbunyi)", r"\1\3", text)
    text = re.sub(r"\b(Pasal\s+)(\d+[A-Z]{0,2}|[a-z]\d{1,2})\b", article, text)
    years = set(re.findall(r"\b[Tt]ahun\s+((?:19|20)\d\d)\b", plain))

    def year(m):
        fits = {y for i in range(5) if (y := m[2][:i] + m[2][i + 1:]) in years}
        return f"{m[1]}{min(fits)}" if len(fits) == 1 else m[0]
    text = re.sub(r"\b([Tt]ahun\s+)((?:19|20)\d{3})\b", year, text)
    # "ayat (95)" for ayat (5): no article has that many paragraphs, and the layer names none
    return re.sub(r"(\b[Aa]yat\s*\()(9[56]|3[25]|56|8[36]|48)\)", lambda m: m[0] if f"({m[2]})" in layer else f"{m[1]}{_DOUBLED[m[2]]})", text)


_DOUBLED = {"95": 5, "96": 6, "32": 3, "35": 3, "56": 5, "83": 8, "86": 8, "48": 4}  # one digit read as two, as the rows of paragraphs show


def far_apart(a, b):
    """How many characters must be changed, added or left out to make `a` into `b`."""
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


_CLOSE = r"[)1lIijJ|!}\]\\tr]"  # what a scan makes of the closing bracket
_ROW = {**_LOOKS, "1": "1IlLi!|tJrfT", "4": "4Aa", "5": "5Ss", "6": "6bG"}  # the row says which one it is
_MARK = re.compile(r"\((\s?\S{0,4}?\s?\)?)(?=\s|$)")
_AYAT = re.compile(r"(\b[Aa]yat\s*\() ?(?:([lIiLtrfsa]|[lIsS](?=[a-e]\))|\d{1,2})([a-e]?) ?\)(?!\s+dari\s+Catatan)|(\d{1,2}?|[lIs])([a-e]?)" + _CLOSE +
                   r"(?:[.,'\u2019](?=[,.;:]))?(?=[\s,.;:']|$)|(U)(?=[\s,.;:]|$))")
_BARE = re.compile(r"[lIi{|!t](\d{1,2}?[a-e]?" + _CLOSE + r")(?=\s|$)")  # the opening bracket misread as well: "l2l", "{21"
_OPEN = re.compile(r"(\d{1,2}\))\s+(?=[A-Z][a-z])")  # ... or lost: "4) Besaran", also an item of a list
_AYAT_BARE = re.compile(r"(\b[Aa]yat)(\s*)(?:[lIi{|!tf]|(?<=\s)1?(?=\d\)))(\d{1,2}?[a-e]?)" + _CLOSE + r"(?=[\s,.;:']|$)")
_ALONE = {**dict.fromkeys("lIiLtrfU", "1"), "s": "5", "S": "5", "a": "4"}  # not S (5 or 8), T (1 or 7), Z (2 or 7) alone


@lru_cache(None)
def _reads(token, n, letter=""):
    """Whether what stands after a bracket, "21" or "l)", can be the paragraph number n."""
    digits = "".join(f"[{re.escape(_ROW[d])}]" for d in str(n))
    return bool(re.fullmatch(rf"\s?[.,]?{digits}{letter}(?:(?<=\d)[iIl|!j](?=\)))?\s?{_CLOSE}?" + ("|U" if n == 1 and not letter else ""), token))


_LETTER_L = re.compile(r"((?:\b[Pp]asal\s+\d+[A-Z]*|\bayat\s*\(\d+[a-z]?\)|\bhuruf\s+[a-z],?(?:\s+(?:dan/atau|dan|atau|sampai\s+dengan))?)\s+huruf\s+)1(?=[\s,.;)](?!\d))")
_UNREAD = re.compile(r"(?<=[.;])(?<!\.\.)(?<!\. \.)\s+\((?:\u2014?\u00a3|[$:!?&OQ\u2014]|)\)\s+(?=[A-Z][a-z]+\s+\w)")
# where the row lacks one number, anything like a bracket at the start of a sentence can be it: "(S)", "f5)", "(3 Pemegang", "(7/)"
_GAP = re.compile(r"(?<=[.;:,])(?<!\.\.)(?<!\. \.)\s+((?=\S*[()])[^\w\s]?\S{1,4}|[f{]\d)[.|]?\s+(?=[\"\u201c]?[A-Z][a-z]+\s+\w)")
_ROW_START = re.compile(r"(?m)^(?:\s*Pasal\s+\d+[A-Z]{0,2}\s*$|\((\d{1,2})[a-e]?\)(?=\s))")


def _unread(text):
    """"... Hari. (\u00a3) Pengaturan ...": the paragraph missing between (4) and (6), or the one behind the last."""
    def number(m):
        before = [x[1] for x in _ROW_START.finditer(text, max(0, m.start() - 9000), m.start())][-1:]
        after = _ROW_START.search(text, m.end())
        if not before or not before[0] or not after or after[1] and int(after[1]) != int(before[0]) + 2:
            return m[0]
        return f"\n({int(before[0]) + 1}) "
    text = _UNREAD.sub(number, text)
    rows = list(_ROW_START.finditer(text))
    for x, y in reversed([*zip(rows, rows[1:])]):
        if x[1] and y[1] and int(y[1]) == (n := int(x[1]) + 1) + 1:
            # not "(2A)" or "(5)", which can be read, and not an item "b)", "6)"
            listed = re.search(rf"\s1({n - 1}|{n + 1})\)\s", text[x.end():y.start()])  # "12)" between 11) and 13)
            there = [m for m in _GAP.finditer(text, x.end(), y.start()) if m[1] == f"1{n})" and not listed or not re.fullmatch(r"\(\d{1,2}[A-Za-z]?\)|(?:\d{1,2}|[a-z*])\)", m[1])]
            if len(there) == 1:
                text = f"{text[:there[0].start()]}\n({n}) {text[there[0].end():]}"
    return text


def _items(text):
    """The items i and l of a list, which a scan reads as 1: "k. tahap; 1. tautan; dan m. nomor"."""
    lines = text.split("\n")
    items = [(i, m) for i, line in enumerate(lines) if (m := re.match(r"([a-z]|\d{1,2}|[I|!])[.,](?=\s+\S)", line))]
    for (_, a), (i, b), (_, c) in zip(items, items[1:], items[2:] + [(0, None)]):
        right = {"h": "i", "k": "l"}.get(a[1])
        if right and b[1] in "1I|!l" and b[1] != right and not lines[i - 1].rstrip().endswith(":") and (
                c and c[1] in {"i": "jk", "l": "m"}[right] or re.search(r"\b(?:dan|atau)\s*$", lines[i - 1]) and not (c and c[1] == "2")):
            lines[i] = right + lines[i][1:]
    return "\n".join(lines)


def paragraphs(text):
    """Paragraph numbers in references ("ayat (21") and at the start of a line, where their row tells what they are."""
    text = _items(text)
    for _ in range(4):  # a number put right can be what its neighbour is judged by
        text, was = _unread(_paragraphs(text)), text
        if text == was:
            break
    return _LETTER_L.sub(r"\1l", text)  # "Pasal 231 huruf 1"


def _references(text):
    def reference(m):
        n, letter = m[2] or m[4] or m[6], m[3] or m[5] or ""
        return f"{m[1]}{_ALONE.get(n, n)}{letter})"
    return _AYAT_BARE.sub(lambda m: f"{m[1]}{m[2] or ' '}({m[3]})", _AYAT.sub(reference, text)).split("\n")


def _paragraphs(text):
    lines = _references(re.sub(r"\(\s?(?:5S|S5)\s?\)", "(5)", text))
    marks = []  # line, what stands after the bracket ("" for an article: its paragraphs start at 1), where it ends, bracket read?
    for i, line in enumerate(lines):
        if re.match(r"P\w{3,5}\s?\S{1,7}\s*$", line):
            marks.append((i, "", 0, True))
        elif i and re.search(r"\bayat\s*$", lines[i - 1], re.I):
            continue
        elif (m := _MARK.match(line)) and (")" in m[1] or not re.match(r"[^()]*\)", line[m.end():])):  # not "(1 ton)"
            marks.append((i, m[1], m.end(), True))
        elif m := _BARE.match(line) or _OPEN.match(line):
            marks.append((i, m[1], m.end(1), False))
    marks.append((len(lines) + 9, "", 0, True))

    def sound(k):
        m = marks[k][3] and re.fullmatch(r"\s?(\d{1,2})[a-hkm-z]?\s?\)[.,;:]*", marks[k][1])
        return int(m[1]) if m else None
    last = 0
    for k, (i, token, end, bracket) in enumerate(marks[:-1]):
        if not token or sound(k) is not None:
            last = sound(k) or 0
            continue
        after = marks[k + 1][1]
        opens = k and not marks[k - 1][1] and i - marks[k - 1][0] <= 3
        if not bracket and _OPEN.match(lines[i]):  # "2) ..." is a paragraph only where it alone is missing
            fits = (last + 1, "") if (last or opens) and token == f"{last + 1})" and sound(k + 1) == last + 2 else None
            if not fits:
                continue  # an item: the paragraph it stands in goes on
        elif not bracket:
            fits = next((x for x in [(last + 1, ""), *[(last, c) for c in "abcd" if last]] if (last or opens) and _reads(token, *x)), None)
        elif re.fullmatch(r"\s?\dS\s?\)", token) and last + 1 in (5, int(token.strip()[0])):  # "(8S)" is 8, "(9S)" 5
            fits = (last + 1, "")
        elif token == ")":
            fits = (last + 1, "") if sound(k + 1) == last + 2 else None
        else:
            fits = next((x for x in [(last + 1, ""), *[(last, c) for c in "abcd" if last], (1, "")] if _reads(token, *x)), None)
        if fits and re.fullmatch(r"\s?\d{1,2}[iIl|!j]\)", token) and not re.match(r"\s*[\"\u201c]?[A-Z]", lines[i][end:]):
            fits = None  # "(1i) terhadap" is an item (ii)
        if fits and re.fullmatch(r"\s?[A-TV-Za-z]\s?[)j]?", token):  # "(l)", "(a)" can be letters: "(a) (b) (c)", "(i) (ii)", "(L) litre", "(I hereby"
            c, near = token.strip(" )j") or "j", [m[1].strip(" )") for m in (marks[k - 1] if k else marks[-1], marks[k + 1])]
            listed = any(len(x) == 1 and x.isalpha() and abs(ord(x) - ord(c)) == 1 for x in near) or c == "i" and near[1] in ("ii", "il", "li")
            if listed or not (_reads(after, fits[0] + 1) or fits[0] == 1 and opens or fits[0] > 1 and last == fits[0] - 1 and not after):
                fits = None
        if fits:
            lines[i] = f"({fits[0]}{fits[1]})" + lines[i][end:]
            last = fits[0]
    return "\n".join(_by_row(lines))


def _by_row(lines):
    """A paragraph number that can be read, but not in this place: "(95)" or "(9)" between (4) and (6) is (5). The same
    for the items of a list: "135." between 34. and 36. is 35."""
    marks = []  # line, number (0 for an article, None for one not to be judged), a letter behind it as in (2a)?
    for i, line in enumerate(lines):
        if re.fullmatch(r"\s*Pasal\s+\d+[A-Z]{0,2}\s*", line):
            marks.append((i, 0, False))
        elif i and re.search(r"\bayat\s*$", lines[i - 1], re.I):
            continue  # "pada ayat / (3) huruf a": a reference
        elif re.match(r"\(\s?\)\s+[A-Z][a-z]+\s\w", line):
            marks.append((i, 99, False))  # nothing between the brackets
        elif m := re.match(r"\(\s?(\d{1,2})\s?(?:\)|(?<=\d\d)(?=\s))\s*(.*)", line):
            words = len(re.findall(r"[^\W\d_]{2,}", m[2]))
            if words < 4 and re.search(r"\. ?\.|\u2026", m[2]) or words < 2:
                continue  # "(2) Usulan . . ." at the foot of a page
            sentence = re.match(r"[\"\u201c]?[A-Z]", m[2]) and not (i and re.search(r"\b(?:ayat|dan|atau|dengan|pada)\s*$|,\s*$", lines[i - 1], re.I))
            marks.append((i, int(m[1]) if sentence else None, False))
        elif m := re.match(r"\((\d{1,2})[a-e]\)\s+[A-Z]", line):
            marks.append((i, int(m[1]), True))
        elif re.match(r"\(\s?(?!nol\b)\w{1,3}\s?(?:\)|[1lI](?=\s|$))", line):  # "(nol koma dua lima persen)."
            marks.append((i, None, False))
    marks.append((len(lines), 0, False))
    for k in range(1, len(marks) - 1):
        (at, last, _), (i, n, letter), (_, after, more) = marks[k - 1:k + 2]
        if last is None or not n or letter or after is None or n == last + 1 or last == 0 and i - at > 3 or n == 1:
            continue  # "(1)" opens an article, also one whose heading cannot be read
        opened = next((j for j in range(k - 1, -1, -1) if not marks[j][1]), -1)
        if n < last and n not in [x[1] for x in marks[opened + 1:k]]:
            continue  # (4), (3), (6): lines in the wrong order
        due = last + 1
        if after == due + (not more) or after in (0, 99) and last and n > due and (n > 9 and str(due) in str(n) or (due, n) == (5, 9)):
            pass
        elif due < (twice := _DOUBLED.get(str(n), 0)) <= due + 1 and (after == 0 or after > twice or after == twice and more):
            due = twice  # "(96)" after (4): (5) stands somewhere in the lines between
        else:
            continue
        lines[i], marks[k] = re.sub(r"^\(\s?\d*(?:\s?\))?\s*", f"({due}) ", lines[i]), (i, due, False)
    items = [(i, m) for i, line in enumerate(lines) if (m := re.match(r"(\d{1,3})\.\s+(?=[\"\u201c]?[A-Z][a-z]\S*\s+\S+\s+\S)", line)) and not re.search(r"\. ?\.|\u2026", line)]
    no = [int(m[1]) for _, m in items]
    for k in range(1, len(items) - 1):
        (i, y), due = items[k], no[k - 1] + 1
        if due > 9 and no[k] != due and far_apart(str(due), y[1]) == 1 and (no[k + 1] == due + 1 or far_apart(str(due + 1), str(no[k + 1])) == 1 and due + 2 in no[k + 2:k + 3]):
            lines[i], no[k] = f"{due}. " + lines[i][y.end():], due
    return lines


if __name__ == "__main__":
    for words, v in {"tiga puluh": ("30", ""), "seratus dua puluh lima": ("125", ""), "sebelas": ("11", ""), "lima belas": ("15", ""),
                     "satu miliar lima ratus juta": ("1500000000", ""), "seribu": ("1000", ""), "nol koma satu empat": ("0", "14"), "nol koma nol tujuh puluh lima": ("0", "075"),
                     "dua koma dua puluh lima": ("2", "25"), "nol": ("0", ""), "sem bilan": ("9", ""), "dua puluhtiga": ("23", "")}.items():
        assert in_words(words) == v, (words, in_words(words))
    assert in_words("delapan sembilan nol tiga") is None and in_words("hari kerja") is None and in_words("koma lima") is None
    for was, right in {"dalam Pasal 4O2 ayat (1), Pasal l7O, Pasal 126, Pasal L2T dan Pasal 1 5 ayat (2)": "dalam Pasal 402 ayat (1), Pasal 170, Pasal 126, Pasal 127 dan Pasal 15 ayat (2)",
                       "x\nPasal 1O\n(1) y": "x\nPasal 1O\n(1) y", "yakni Pasal 9OA, Pasal 14H, Pasal 14I, dan Pasal 14J": "yakni Pasal 90A, Pasal 14H, Pasal 14I, dan Pasal 14J",
                       "Pasal 28I ayat (1) dan Pasal 29 Undang-Undang Dasar": "Pasal 28I ayat (1) dan Pasal 29 Undang-Undang Dasar",
                       "Pasal 69N, dan Pasal 69O sehingga": "Pasal 69N, dan Pasal 69O sehingga", "Undang-Undang Nomor L7 Tahun 2OO8": "Undang-Undang Nomor 17 Tahun 2008",
                       "Tahun 20L4 Nomor I54, Tambahan": "Tahun 2014 Nomor 154, Tambahan", "Nomor 118/PMK.Ol/2021 dan Tahun 202 5": "Nomor 118/PMK.01/2021 dan Tahun 2025",
                       "tanggal I Januari 2023 dan 17 Oktober 2O 19": "tanggal 1 Januari 2023 dan 17 Oktober 2019", "Nomor 573l', dinyatakan": "Nomor 573l', dinyatakan",
                       "per paket 1.OOO.OO0,O0 per 3O orang": "per paket 1.000.000,00 per 30 orang", "SiO 2 + Al 2O3 + Fe 2O3": "SiO 2 + Al 2O3 + Fe 2O3", "10O' Lintang; (6O) Dalam": "10O' Lintang; (6O) Dalam",
                       "Angka 2T Pasal 5l, AngkaT2": "Angka 27 Pasal 51, Angka 72", "drum 200L, 107,59o BT, Nomor III.A.11": "drum 200L, 107,59o BT, Nomor III.A.11"}.items():
        assert numbers(was) == right, (was, numbers(was))
    waste = "Bahan Berbahaya dan Beracun yang selanjutnya disingkat B3. Limbah B3, Limbah B3, Limbah B3, "
    assert numbers(waste + "Limbah 83, Limbah B2 kategori 2, Limbah nonB2 dan 83 lokasi") == waste + "Limbah B3, Limbah B3 kategori 2, Limbah nonB3 dan 83 lokasi"
    assert numbers("Pasal 1O (1) y\nPasal 2OA\nz", headings=True) == "Pasal 10 (1) y\nPasal 20A\nz"
    assert repair("3,OOYo dari harga, 5,7oh di Tahun 2023, UU No. 5 yo. PP") == "3,00% dari harga, 5,7% di Tahun 2023, UU No. 5 yo. PP"
    for was, right in {"60% (enam persen)": "6% (enam persen)", "37o (tiga persen)": "3% (tiga persen)", "3090 (tiga puluh persen)": "30% (tiga puluh persen)",
                       "595 (lima persen)": "5% (lima persen)", "l,5o/o (satu koma lima persen)": "1,5% (satu koma lima persen)",
                       "60%o (enam puluh persen)": "60% (enam puluh persen)", "looo/o (seratus persen)": "100% (seratus persen)", "2 5olo (dua puluh lima persen)": "25% (dua puluh lima persen)",
                       "Rp1O.OOO.OOO,OO (sepuluh juta rupiah)": "Rp10.000.000,00 (sepuluh juta rupiah)", "Rpl2.000.000,- (dua belas juta rupiah)": "Rp12.000.000,- (dua belas juta rupiah)",
                       "RpO,OO (nol rupiah)": "Rp0,00 (nol rupiah)", "8.80O (delapan ribu delapan ratus)": "8.800 (delapan ribu delapan ratus)", "lO (sepuluh)": "10 (sepuluh)",
                       "disisipkan I (satu) pasal": "disisipkan 1 (satu) pasal", "1 0 (sepuluh)": "10 (sepuluh)", "0, 5% (nol koma lima persen)": "0,5% (nol koma lima persen)",
                       "4026 (empat puluh persen)": "40% (empat puluh persen)", "52 (lima persen)": "5% (lima persen)", "756 (tujuh puluh lima persen)": "75% (tujuh puluh lima persen)", "Rp120,000.000,00 (seratus dua puluh juta rupiah)": "Rp120.000.000,00 (seratus dua puluh juta rupiah)", "1%0 (satu permil)": "1\u2030 (satu permil)"}.items():
        assert repair(f"sebesar {was} dari") == f"sebesar {right} dari", (was, repair(was))
    for was, right in {"Rp10.000.C00.000,00 (sepuluh miliar rupiah)": "Rp10.000.000.000,00 (sepuluh miliar rupiah)", "Rpa.8O0.OOO.0OO,00 (empat miliar delapan ratus juta rupiah)": "Rp4.800.000.000,00 (empat miliar delapan ratus juta rupiah)",
                       "Rp100.900.000,00 (seratus\njuta rupiah)": "Rp100.000.000,00 (seratus\njuta rupiah)", "Rp3.OOO.0O,.r.COU,OO (tiga miriar rupian)": "Rp3.000.000.000,00 (tiga miriar rupian)",
                       "Rp25.000.0Lu,00 (dua puluh lima juta rupiah)": "Rp25.000.000,00 (dua puluh lima juta rupiah)", "99,9990 (sembilan puluh sembilan\nkoima sembilan sembilan persen)": "99,99% (sembilan puluh sembilan\nkoima sembilan sembilan persen)",
                       "5120 (llima puluh satu persen)": "51% (llima puluh satu persen)", "3090 (tiga puluh per seratus)": "30% (tiga puluh per seratus)", "3% (tiga perseratus)": "3% (tiga perseratus)", "7O (tqiuh puluh)": "70 (tqiuh puluh)", "5O (Iima puluh)": "50 (Iima puluh)", "7.5O0 (tqjuh ribu lima ratus)": "7.500 (tqjuh ribu lima ratus)"}.items():
        assert repair(f"sebesar {was} dari") == f"sebesar {right} dari", (was, repair(was))
    assert repair("1090 (sepuluh persenj dari") == "10% (sepuluh persenj dari"
    assert repair("6 lenam) bulan, 209 {dua puluh persen) dan 5 lama) atau 7 tempat) x") == "6 (enam) bulan, 20% (dua puluh persen) dan 5 lama) atau 7 tempat) x"
    assert repair("sedikit 7990 (tujuh puluh lima persen), 38 (tiga persen) atau 309 f(tiga puluh persen)") == "sedikit 7990 (tujuh puluh lima persen), 3% (tiga persen) atau 30% (tiga puluh persen)"
    layer = "75% (tujuh puluh lima persen), 30% (tiga puluh satu persen), Rp10.000.000.000,00 (sepuluh miliar rupiah), 90 (sembilan puluh) Hari, Republik Indonesia Nomor 6856)"
    assert repair("Menteri, 320 (tiga perseri) atau 4096 (ernpat puluh persen)") == "Menteri, 3% (tiga perseri) atau 40% (ernpat puluh persen)"
    assert settle("(1) Turan program JKP wajib. Besaran iuran itu. Perjanjian Kerja itu; Perjanjian Kerja ini", "(1) Iuran program JKP wajib. Besaran iuran itu. Perjanjian Keda itu; Perjanjian Keda ini") == (
        "(1) Turan program JKP wajib. Besaran iuran itu. Perjanjian Kerja itu; Perjanjian Kerja ini")  # the first word has no neighbour
    assert settle("ayat (1) Turan program JKP wajib. Besaran iuran itu. Perjanjian Kerja itu; Perjanjian Kerja ini", "ayat (1) Iuran program JKP wajib. Besaran iuran itu. Perjanjian Keda itu; Perjanjian Keda ini") == (
        "ayat (1) Iuran program JKP wajib. Besaran iuran itu. Perjanjian Kerja itu; Perjanjian Kerja ini")
    assert settle("Pasal 11\n(1) x\nPasal 111\n(1) PAK sebagaimana dimaksud dalam Pasal\n11l ayat (4) huruf a dan Pasal o6", "Pasal 11\n(1) x\nPasal 111\n(1) PAK sebagaimana dimaksud dalam Pasal\n11 a yat (4) huruf a dan Pasal 111\n") == (
        "Pasal 11\n(1) x\nPasal 111\n(1) PAK sebagaimana dimaksud dalam Pasal\n11 ayat (4) huruf a dan Pasal o6")
    assert settle("7. Ketentuan ayat (2) Pasal 31l diubah, sehingga Pasal 31\nberbunyi:", "x") == "7. Ketentuan ayat (2) Pasal 31 diubah, sehingga Pasal 31\nberbunyi:"
    assert repair("Hurufa\nCukup jelas. ayat (1) hurufd dan huruft b") == "Huruf a\nCukup jelas. ayat (1) huruf d dan huruft b"
    assert settle("yang boleh melakukan usaha itu, dan elakukan", "yang boleh m elakukan usaha itu, dan elakukan") == "yang boleh melakukan usaha itu, dan elakukan"
    assert settle("ada agar itu. batuan meliputi agat, andesit. BAB XVII A BAB XVIII B", "ada agar itu. batuan meliputi agar, andesit. BAB XVII A BAB XVII B") == "ada agar itu. batuan meliputi agat, andesit. BAB XVII A BAB XVIII B"
    assert settle("ada provinsi itu. berkedudukan diprovinsi atau", "ada provinsi itu. berkedudukan d i\nprovinsi atau") == "ada provinsi itu. berkedudukan di provinsi atau"
    assert settle("Pasal 11\n(1) Turan program JKP wajib. Besaran iuran itu", "Pasal I I\nIuran program JKP wajib. Besaran iuran itu") == "Pasal 11\n(1) Iuran program JKP wajib. Besaran iuran itu"
    assert settle("Pasal 21\n(1) x dimaksud dalam Pasal 211 ayat (2) huruf a. Tahun 20235", "Pasal 21\n(1) x dimaksud dalam Pasal 21 ayat (2) huruf a. Tahun 2023") == "Pasal 21\n(1) x dimaksud dalam Pasal 21 ayat (2) huruf a. Tahun 2023"
    assert settle("Pasal 28H ayat (4), Pasal 281 ayat (3)", "Pasal 28H ayat (4), Pasal 28I ayat (3)") == "Pasal 28H ayat (4), Pasal 28I ayat (3)"
    assert settle("Pasal 24, Pasal 51 ayat (1) dan ayat (9), Pasal 52", "Pasal24, Pasal 51 ayat (1) dan ayat (5), Pasal 52") == "Pasal 24, Pasal 51 ayat (1) dan ayat (5), Pasal 52"
    assert paragraphs("Pasal 7\n(1) Satu itu ada.\n(2) Dua itu ada.\n(3) Tiga itu ada.\n(4) Empat itu ada.\n(9S) Lima itu ada.\n(6) Enam itu ada.\n(7) Tujuh itu.\n(8S) Delapan itu.") == (
        "Pasal 7\n(1) Satu itu ada.\n(2) Dua itu ada.\n(3) Tiga itu ada.\n(4) Empat itu ada.\n(5) Lima itu ada.\n(6) Enam itu ada.\n(7) Tujuh itu.\n(8) Delapan itu.")
    assert settle("ayat (95) dan ayat (32)", "ayat (5) dan ayat (32)") == "ayat (5) dan ayat (32)"
    assert settle("Larangan sebagaimana dimaksud pada ayat (I1)\ndikecualikan", "Larangan sebagaimana dimaksud pada ayat (1)\ndikecualikan") == "Larangan sebagaimana dimaksud pada ayat (1)\ndikecualikan"
    assert settle("Penetapan Produk sebagaimana dimaksud pada\nayat (9) dilakukan paling lama, tetapi ayat (9) tetap", "Penetapan Produk sebagaimana dimaksud pada ayat (5) dilakukan paling lama, tetapi ayat (9) tetap") == (
        "Penetapan Produk sebagaimana dimaksud pada\nayat (5) dilakukan paling lama, tetapi ayat (9) tetap")
    assert settle("7990 (tujuh puluh lima persen), 3090 (tiga puluh satu persen), Rp10.000.050.000,00 (sepuluh miliar rupiah), 20 (sembilan puluh) Hari, 45 (empat puluh) Hari, Republik Indonesia Nomor 68506)", layer) == (
        "75% (tujuh puluh lima persen), 30% (tiga puluh satu persen), Rp10.000.000.000,00 (sepuluh miliar rupiah), 90 (sembilan puluh) Hari, 45 (empat puluh) Hari, Republik Indonesia Nomor 6856)")
    assert repair("tarif 25o/o, 60/o dan 5,OOo/o atau Rpl0.OOO,OO per ton di Solo") == "tarif 25%, 6% dan 5,00% atau Rp10.000,00 per ton di Solo"
    assert settle("Rp2.000.091.500,00 (tiga miliar rupian), 511,789 (lima puluh satu koma tujuh delapan persen)", "Rp3.OOO.0O,.r.COU,OO (tiga miriar rupian), 51,78o/o (lima puluh satu koma tujuh delapan persen)") == (
        "Rp3.000.000.000,00 (tiga miliar rupian), 51,78% (lima puluh satu koma tujuh delapan persen)")
    # left alone: Roman numbers, a slip in the rule, sound figures
    for same in ("1%o per tahun", "0,50/0,70/0,85", "Rp. 5S00.000.000", "golongan I (satu)", "eselon II (dua)", "35 (tiga puluh) hari", "RpS50.000.000,00 (lima puluh juta rupiah)", "7oo/o (sepuluh persen)", "25% (dua persen)", "2,500 (dua ribu lima ratus)", "Rp705.000.000.000,00 (tujuh ratus miliar rupiah)", "Rp9.990.000.000,00 (sembilan miliar sembilan ratus juta rupiah)", "Rp500.000.000,00 (lima ratus miliar rupiah)", "Rp5.000.0000.000,00 (lima miliar rupiah)", "huruf a (empat)", "S (lama)", "6 (bulan)", "4 (empat belas)", "3,8 (tiga persen)", "35% (tiga persen)", "2%, (dua persen)", "30% (tiga puluh persen)", "Rp. 480.000,- (empat ratus delapan puluh ribu rupiah)", "Rp5.000,00 (lima ribu rupiah)"):
        assert repair(same) == same, repair(same)
    assert paragraphs("dalam Pasal 231 huruf 1, ayat (l) huruf k, dan huruf 1. Jenis huruf 1. Kop") == "dalam Pasal 231 huruf l, ayat (1) huruf k, dan huruf l. Jenis huruf 1. Kop"
    assert settle("Perizinan berusaha sebagaimana dimaksud pada ayat ($) harus memenuhi norma", "Perizinan berusaha sebagaimana dimaksud pada ayat (5) harus memenuhi norma") == (
        "Perizinan berusaha sebagaimana dimaksud pada ayat (5) harus memenuhi norma")
    assert paragraphs("Pasal 7\n(1) Satu itu. () Dua itu.\n(3) Tiga itu. (\u00a3) Empat itu.\nPasal 8\n(1) Satu . .. () Satu itu.\nPasal 9") == (
        "Pasal 7\n(1) Satu itu.\n(2) Dua itu.\n(3) Tiga itu.\n(4) Empat itu.\nPasal 8\n(1) Satu . .. () Satu itu.\nPasal 9")
    assert paragraphs("h. asas satu; dan\n1. asas dua.\nk. tiga;\n1. empat;\nm. lima; dan\nk. enam:\n1. tujuh;\n2. delapan.\nh. alat; dan\n1. satu:\n2. dua.") == (
        "h. asas satu; dan\ni. asas dua.\nk. tiga;\nl. empat;\nm. lima; dan\nk. enam:\n1. tujuh;\n2. delapan.\nh. alat; dan\n1. satu:\n2. dua.")
    assert capital_i("Persetujuan lmpor dan luran di lndonesia; impor, iuran, lkan ikan, lbs") == "Persetujuan Impor dan Iuran di lndonesia; impor, iuran, lkan ikan, lbs"
    row = "Pasal 5\n(l) Satu.\n(21 Dua, ayat (21, ayat (3) dan ayat (71 huruf a.\n(2al Dua a, dimaksud pada ayat\n(21 tetap.\n(3) Tiga ayat (l) dan ayat (a).\n(41 Empat.\n() Lima.\n(6) Enam.\nPasal 6\nU Satu.\n(a) huruf."
    assert paragraphs(row) == "Pasal 5\n(1) Satu.\n(2) Dua, ayat (2), ayat (3) dan ayat (7) huruf a.\n(2a) Dua a, dimaksud pada ayat\n(2) tetap.\n(3) Tiga ayat (1) dan ayat (4).\n(4) Empat.\n(5) Lima.\n(6) Enam.\nPasal 6\nU Satu.\n(a) huruf.", paragraphs(row)
    assert paragraphs("ayat (2l., ayat (ll, ayat (Sa) dan ayat (U") == "ayat (2), ayat (1), ayat (5a) dan ayat (1)"
    assert paragraphs("Pasal 7\n(1) Satu ayat l2l dan ayat\n{21 huruf a.\nl2l Dua.\n{31 Tiga.\nl4) Empat ayatl2al,") == (
        "Pasal 7\n(1) Satu ayat (2) dan ayat\n(2) huruf a.\n(2) Dua.\n(3) Tiga.\n(4) Empat ayat (2a),")
    assert paragraphs("Pasal 3\n(1) Satu itu.\n(2) Dua itu.\n(32) Tiga itu.\n(4) Empat ayat f1) dan ayat 4).\n(5) Lima ...\n(95) Lima itu.\nPasal 4\n(13) Satu itu.\n(2) Dua itu.") == (
        "Pasal 3\n(1) Satu itu.\n(2) Dua itu.\n(3) Tiga itu.\n(4) Empat ayat (1) dan ayat (4).\n(5) Lima ...\n(5) Lima itu.\nPasal 4\n(1) Satu itu.\n(2) Dua itu.")
    assert paragraphs("33. Upah adalah hak.\n34. Peserta adalah orang.\n135. Kanal adalah jaringan.\n36. Dokter adalah orang.") == (
        "33. Upah adalah hak.\n34. Peserta adalah orang.\n35. Kanal adalah jaringan.\n36. Dokter adalah orang.")
    assert paragraphs("24. Upah adalah hak.\n29. Peserta adalah orang.\n260. Kanal adalah jaringan.\n27. Dokter adalah orang.") == "24. Upah adalah hak.\n25. Peserta adalah orang.\n26. Kanal adalah jaringan.\n27. Dokter adalah orang."
    assert paragraphs("Pasal 5\n(1) Tarif itu 0,25%\n(nol koma dua lima persen).\n(22 Harga jual itu ada.\nPasal 6") == "Pasal 5\n(1) Tarif itu 0,25%\n(nol koma dua lima persen).\n(2) Harga jual itu ada.\nPasal 6"
    assert paragraphs("24. Upah adalah hak.\n29. Peserta adalah orang.\n26. Kanal adalah jaringan.") == "24. Upah adalah hak.\n25. Peserta adalah orang.\n26. Kanal adalah jaringan."
    assert paragraphs("Pasal 8\n(1j Satu itu.\n2) Dua itu.\n(3) Tiga itu:\n1) Butir satu.\n2) Butir dua.\n(96) Lima (5S) itu.\n(7) Tujuh ayat (5S).") == (
        "Pasal 8\n(1) Satu itu.\n(2) Dua itu.\n(3) Tiga itu:\n1) Butir satu.\n2) Butir dua.\n(96) Lima (5) itu.\n(7) Tujuh ayat (5).")
    assert paragraphs("Pasal 9\n(1i) Satu itu.\n(2) Dua itu.\n(2a) Dua a itu.\n(33 Tiga itu.\n(4) Empat itu. (5S) Lima.\n(96) Enam itu.\n(6a) Enam a itu.") == (
        "Pasal 9\n(1) Satu itu.\n(2) Dua itu.\n(2a) Dua a itu.\n(3) Tiga itu.\n(4) Empat itu. (5) Lima.\n(6) Enam itu.\n(6a) Enam a itu.")
    assert paragraphs("Pasal 4\n(4) Empat itu dimaksud ayat\n(1) dan (2).\n(95) Lima itu dimaksud pada ayat\n(3) saja.\n(6) Enam itu ada.\n() Tujuh itu ada.\n(8) Delapan itu.") == (
        "Pasal 4\n(4) Empat itu dimaksud ayat\n(1) dan (2).\n(5) Lima itu dimaksud pada ayat\n(3) saja.\n(6) Enam itu ada.\n(7) Tujuh itu ada.\n(8) Delapan itu.")
    assert paragraphs("Pasal 1\n(1) Satu itu. (S) Dua itu.\n(3) Tiga itu. f4) Empat huruf (a) itu.\n(5) Lima itu; (6 Enam itu. (7) Tujuh.\n(7) Tujuh itu.") == (
        "Pasal 1\n(1) Satu itu.\n(2) Dua itu.\n(3) Tiga itu.\n(4) Empat huruf (a) itu.\n(5) Lima itu;\n(6) Enam itu. (7) Tujuh.\n(7) Tujuh itu.")
    assert paragraphs("Pasal 2\n(1) Satu itu ada.\n(2) Dua itu ada.\n(3) Tiga itu ada.\n(48) Empat itu ada.\n() Lima itu ada.\nPasal 3") == "Pasal 2\n(1) Satu itu ada.\n(2) Dua itu ada.\n(3) Tiga itu ada.\n(4) Empat itu ada.\n(5) Lima itu ada.\nPasal 3"
    for same in ("Pasal 9\n(1) Ada satu\n(2) Ada dua\n(4) Ada empat\n(3) Ada tiga\n(6) Ada enam", "Pasal 9\n(1) Ada satu\n(2) Ada dua\n(6) Ada enam\nPasal 10", "Pasal 9\n(1) Ada satu\n(2) Ada dua\n(2) Ada dua\n(3) Ada tiga", "Pasal 9\n(4) Ada empat\n(5) Ada lima", "12) dua belas\n13) tiga belas", "(1) x\nl5l y", "tabel\nl1l x", "(a) x\n(b) y\n(c) z", "Pasal 9\n(1) x\n(enam puluh persen) y\n(3) z", "(L) (L) ( % )", "(1 ton) x", "(1) x\n(2) y:\n(i) a\n(ii) b", "(5) x:\n(a) k\n(b) l", "ayat (S) dan ayat (T)", "ayat (a) dari Catatan 9", "ayat (2) dan ayat (12)", "(1)\n(2)\n(3)", "ayat (2a) dan ayat (10a)", "(Rp)\n(US$)"):
        assert paragraphs(same) == same, paragraphs(same)
    print("figures ok")
