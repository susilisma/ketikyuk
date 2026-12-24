"""Split regulation text into chapters (BAB) and articles (Pasal), and parse
amendment instructions of "Perubahan atas ..." regulations.
"""
import re

from normalize import CITE, extract_citations

# digits as scans misread them: "Pasal 1O2", "Pasal l8", "Pasal T4", and "26E}" for 26B
PASAL = re.compile(r"^Pasal\s+(?![IVXL]+\s*$)([\dOoQUlIiLtrTSs]{1,4}(?:A?[A-Z]?|E[}lIt]))\s*$")
CLEAN_NO = re.compile(r"(\d+)(A?[A-Z]?)")  # inserted articles run A to Z, then AA, AB
PASAL_ROMAN = re.compile(r"^Pasal\s+([IVXL]+)\s*$")
BAB = re.compile(r"^BAB\s+([IVXLC]+[A-Z]?)\s*$")
# chapter headings as scans misread them: "BAB xI", "BAB VNI", "BABV I". No full stop: "BABXI..." is a catchword.
BAB_MISREAD = re.compile(r"^B\s?A\s?B\s*((?:[IVXLivxl1tTrJNnHWY!|]\s?){1,8}A?)$")
_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
# Where the articles end: the gazette line, the elucidation ("PENJEI,ASAN" in some scans) or an annex.
STOP = re.compile(r"^(PENJELASAN\s*$|PENJELASAN\s+ATAS|MEMORI\s+PENJELASAN\b|LAMPIRAN\s*$|LAMPIRAN\s+[IVX]*\s*$|PENJE\S{2,8}N\s*$|"
                  r"I\.\s*UMUM\s*$|(?:II\.?\s*)?PASAL\s+DEMI\s+PASAL\s*$|"
                  r"LEMBARAN\s+NEGARA\s+REPUBLIK\s+INDONESIA\s+TAHUN\b)")

# Bump when the parsing below changes: texts cached by an older parser are then parsed again from their
# stored text (no download, no OCR).
PARSE_VERSION = 2

# Texts cached before parse_pdf stopped it: the hyphen of a page number took the heading below it for the rest of
# a word, and "-4-", "Pasal 6" became "-4Pasal 6".
_GLUED = re.compile(r"(?m)^((?:\d{4}, ?No\.? ?\d+|[A-Z' ]{0,25}NDONESIA)?[^A-Za-z\n]{0,12}[\dtlirLoOIsSEJaAg]{0,4})(?<=\w)"
                    r"((?:Pasa[lJ]\s*[\dOoQUlIiLtrTSs]{1,4}[A-Z]?(?:\s[\dlIi]{1,3})?|Pasal\s+\S{1,6}|BAB\s+[IVXL]+|Bagian\s+Ke\w+|Paragraf\s+\d+)[^\S\n]*)$")
_DIGIT = {**{c: c for c in "0123456789"}, **dict.fromkeys("OoQU", "0"), **dict.fromkeys("lIiLtr", "1"),
          "T": "7", "S": "5", "s": "5"}
_MID_SENTENCE = re.compile(r"(?:\b(?:dalam|dan|atau|pada|dengan|sampai|menurut|ketentuan|atas|antara|serta)|,)$", re.I)


_AMENDS_NEXT = re.compile(r"(?:Beberapa\s+ketentuan|Ketentuan\s+(?:ayat|huruf|angka|Pasal|dalam|Lampiran)\b|Di\s+antara\s+(?:ayat|Pasal)\b|"
                          r"Pada\s+saat\s+(?:Peraturan|Undang)|(?:Peraturan|Undang)\S*\s+.{0,40}ini\s+mulai\s+berlaku)")


def unglue(text):
    return _GLUED.sub(lambda m: f"{m.group(1)}-\n{m.group(2)}"
                      if re.search(r"[\d_.\-]", m.group(1)) or len(m.group(1)) == 1 else m.group(0), text)


def _rank(suffix):  # "" 0, "A" 1, "Z" 26, "AA" 27
    n = 0
    for c in suffix:
        n = n * 26 + ord(c) - 64
    return n


def _readings(token):
    """The (number, suffix) pairs a heading number can stand for, fewest letters first: "2OA" is 20A, "1O" 10 or 1O."""
    token = re.sub(r"E[}lIt]$", "B", token)
    out = []
    for k in range(3):
        num, suffix = token[:len(token) - k], token[len(token) - k:]
        if num and all(c in _DIGIT for c in num) and re.fullmatch(r"A?[A-Z]?", suffix):
            out.append((int("".join(_DIGIT[c] for c in num)), suffix))
    return out


def article_no(token, last, ahead=()):
    """(number, suffix) a heading stands for, or None when it cannot be told.

    `last` is the article before it, `ahead` the numbers of the next clean headings. "1O" is 10 after article 9, but
    326O after 326N is an inserted article.
    """
    readings = _readings(token)
    if last in readings:
        return last  # "Pasal 47" at the foot of a page and "Pasal 4T" on top of the next

    def step(r):
        if r[0] == last[0] and r[1]:
            d = _rank(r[1]) - _rank(last[1])
            return d / 10 if 0 < d <= 3 else None
        return r[0] - last[0] if 0 < r[0] - last[0] <= 3 and _rank(r[1]) <= 3 else None

    near = [r for r in readings if step(r) is not None]
    if near:
        return min(near, key=step)
    m = CLEAN_NO.fullmatch(token)
    if token == f"{last[0]}8" and last[1] == "A":
        return last[0], "B"  # "388" after 38A
    if m and m.group(2).endswith("O"):
        return readings[0]
    if m and not m.group(2) and any(n < int(token) for n in ahead):  # the numbers after it are lower: a letter misread?
        stem, digit = int(token) // 10, token[-1]
        if digit == "8" and max(1, last[0]) <= stem <= min(ahead) and (last[1] or "A") == "A":
            return stem, "B"  # "168" between 16A and 16C
        if stem == last[0] and last[1] + digit in ("N0", "H1", "F6", "R5", "Y2"):
            return stem, {"0": "O", "1": "I", "6": "G", "5": "S", "2": "Z"}[digit]
    fits = [n for n in range(last[0] + 1, min([*ahead, last[0] + 1][0], last[0] + 4))
            if len(str(n)) == len(token) and sum(a != b for a, b in zip(str(n), token)) == 1]
    if (m and int(m.group(1)) < last[0] - 1 and len(fits) == 1 and (m.group(2) or ahead[:1] == [last[0] + 2])):
        return fits[0], ""  # "35C" between 349 and 351, "156" between 165 and 167
    inside = [n for n in ahead if m and last[0] < n < int(m.group(1))]
    if len(inside) >= min(4, max(3, len(ahead))) and sum(x < y for x, y in zip(ahead, ahead[1:])) >= 2:
        # "724" between 123 and 125: taken as it stands, it would hide every article after it. (Numbers that only
        # fall, 6 5 4 3 2, are a page whose text layer runs backwards.)
        return (fits[0], "") if len(fits) == 1 else None
    if m:
        return int(m.group(1)), m.group(2)
    if readings and readings[0][0] > last[0] and (not ahead or readings[0][0] <= ahead[0]):
        return readings[0]
    return None


def loose_no(line, last, ahead, stray=False):
    """The article a heading stands for whose word or spacing the scan spoiled: "Pasai 143", "PasaJ22", "Pasa7224",
    "Pasal 1 13". Left out, its text would stand under the article before. Only the article due next is taken, so that a
    cross-reference at the start of a line is never read as a heading. `stray` lets one mark after the number pass
    ("Pasal 67 ."), which at the foot of a page belongs to the catchword of the next heading."""
    line = re.sub(r"(?<=\w) ?[.,:;]$", "", line) if stray else line
    c = re.sub(r"[^A-Za-z0-9]", "", line)
    if len(line) > 16 or re.search(r"[.,;:]\s*$", line) or PASAL_ROMAN.match(line) or not re.match(r"[PpF][aeoqA][sSe5]", c):
        return None
    end = re.sub(r"[^A-Za-z0-9]", "", line.split()[-1])  # "Pasal ?" has no number, whatever its l looks like
    due = next((n for n in ahead if n > last[0]), None)  # the next heading that can be read
    after = [(last[0], chr(ord(last[1]) + 1))] if len(last[1]) == 1 and last[1] < "Z" else []
    for n, suffix in after + [(last[0] + k, "") for k in (1, 2, 3)]:
        tail = f"{n}{suffix}"
        head, got = c[:-len(tail)], c[-len(tail):]
        # letters only, or "Pasa7" for "Pasal": in "Pasal 1 3" the 1 belongs to the number
        if (not suffix and (n >= due if due else n > last[0] + 1)) or not re.fullmatch(r"[A-Za-z]{3,6}|[A-Za-z]{4}\d", head):
            continue
        if " " in line and not (end and (got.endswith(end) or end.endswith(got))):
            continue
        if got.endswith(suffix) and "".join(_DIGIT.get(x, "?") for x in got[:len(got) - len(suffix)]) == str(n):
            return n, suffix
    return None


def _roman(token):
    """19 for "XIX", also for the "xlX" of a scan; None when it is no Roman number."""
    t = re.sub(r"[il1!|]", "I", re.sub(r"\s", "", token)).translate(str.maketrans("vx", "VX"))
    v = [_ROMAN[c] for c in t] if t and all(c in _ROMAN for c in t) else []
    n = sum(-a if a < b else a for a, b in zip(v, [*v[1:], 0]))
    return n if v and to_roman(n) == t else None


def to_roman(n):
    out = ""
    for v, r in ((50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        out, n = out + r * (n // v), n % v
    return out


def chapter_heads(lines):
    """{line index: chapter number} of the headings "BAB XI" with a title below them. A misread one has the number its
    letters give or, where they give none that can follow, the one after the chapter before it: missed, it would leave
    its articles under the chapter before."""
    def title(i):
        t = next((l.strip() for l in lines[i + 1:i + 4] if l.strip()), "")
        letters = [c for c in t if c.isalpha()]
        return (len(letters) > 3 and sum(c.isupper() for c in letters) > 0.7 * len(letters)
                and not re.match(r"B\s?A\s?B|P\s?asal|(?:PRES|FRES|R,?EP|NEP|SA[LT]INAN)", t))
    heads = []
    for i, raw in enumerate(lines):
        line = raw.strip()
        if m := BAB.match(line):
            heads.append((i, m.group(1), _roman(re.sub(r"(?<=[IVXLC])[A-BD-HJKM-UWYZ]$", "", m.group(1)))))
        elif (m := BAB_MISREAD.match(line)) and title(i):
            heads.append((i, None, _roman(m.group(1))))
    out, prev = {}, 0
    for k, (i, label, n) in enumerate(heads):
        after = heads[k + 1][2] if k + 1 < len(heads) else None
        if label is None:
            n = n if n and n > prev else prev + 1
            if after and prev < after <= n:
                continue  # no room for a chapter here
            label = to_roman(n)
        elif n and n == prev and after == n + 2:
            n, label = n + 1, to_roman(n + 1)  # XVII, XVII, XIX: the second is XVIII
        out[i], prev = label, n or prev
    return out


def _reversed_page(pre, following):
    """Articles 1 to n of a first page whose text layer runs backwards ("Pasal 3", "Pasal 2", "Pasal 1", MEMUTUSKAN),
    or []; `following` is the first number after MEMUTUSKAN."""
    at = [(i, int(m.group(1))) for i, l in enumerate(pre) if (m := re.match(r"\s*Pasal\s+(\d+)\s*$", l))]
    if not at or [n for _, n in at] != list(range(len(at), 0, -1)) or following != len(at) + 1:
        return []
    out = []
    for (i, n), end in zip(at, [j for j, _ in at[1:]] + [len(pre)]):
        body = pre[i + 1:end]
        while body and not re.search(r"[a-z]", body[-1]):
            body.pop()  # the rule's title, printed in capitals between MEMUTUSKAN and article 1
        out.insert(0, {"no": str(n), "chapter": None, "text": body})
    return out


def split_articles(text):
    """Return {"preamble": str, "articles": [{"no", "chapter", "text"}], "closing": str}."""
    lines = text.split("\n")
    # Consideranda ("Menimbang/Mengingat") cite other laws' articles on their own lines; skip past them.
    head = next((i for i, l in enumerate(lines) if l.strip().startswith("MEMUTUSKAN")), None)
    if head is not None:
        pre, lines = lines[:head], lines[head:]
    else:
        pre = []
    articles, preamble, chapter = [], pre, None
    cur, closing, pending_bab = None, [], None
    last = (0, "")
    first = next((i for i, l in enumerate(lines) if PASAL.match(l.strip())), 0)
    stop = next((i for i, l in enumerate(lines) if i > first and STOP.match(l.strip())), len(lines))
    clean = [(i, int(m.group(1))) for i, l in enumerate(lines[:stop]) if (m := re.match(r"\s*Pasal\s+(\d+)\s*$", l))]
    if clean and (early := _reversed_page(pre, clean[0][1])):
        articles, last = early, (len(early), "")
        preamble = pre[:next(i for i, l in enumerate(pre) if re.match(r"\s*Pasal\s+\d+\s*$", l))]
    heads = chapter_heads(lines[:stop])
    amends = any(re.match(r"\s*Pasal\s+II\s*$", l) for l in lines[:stop])
    for i, raw in enumerate(lines):
        line = raw.strip()
        if STOP.match(line) and articles:
            closing = lines[i:]
            break
        if i in heads:
            pending_bab = [heads[i]]
            continue
        if pending_bab is not None and len(pending_bab) == 1 and line and not PASAL.match(line):
            chapter = f"BAB {pending_bab[0]} {line}"
            pending_bab = None
            continue
        m = PASAL.match(line)
        loose = None if m else loose_no(line, last, [n for j, n in clean if j > i][:5], not any(
            re.search(r"^\W*P\w{2,5}\s*\w{1,4}(?: \w{1,3})?\s*$", l) for l in lines[i + 1:i + 13]))
        if not articles:
            # "Pasal I" is article 1 when article 2 follows, unless it opens an amendment ("Pasal I  Beberapa ketentuan ... diubah")
            one = loose and loose[0] == 1 or re.fullmatch(r"Pasal\s+I", line) and 1 < next((n for j, n in clean if j > i), 0) < 5
            below = " ".join(lines[i + 1:i + 16])
            defines = re.match(r"(?:(?!di\s?ubah).){0,70}yang\s+dimaksud\s+dengan", below, re.I)
            loose = (1, "") if one and (defines or not amends and not re.search(
                r"di\s?ubah|disisipkan|dihapus", below, re.I)) else None
        if m or loose:
            ahead = [n for j, n in clean if j > i][:5]
            no = loose or article_no(m.group(1), last, ahead)
            # A law that amends others goes back to its own numbers after theirs: 109A, then 23 24 25 26 27.
            resumes = (no and len(ahead) >= 4 and all(0 < b - a <= 3 for a, b in zip([no[0], *ahead], ahead))
                       and (last[0] - no[0] >= 10 or all(a["no"] != str(no[0]) for a in articles)))
            # Guard against a cross-reference wrapped onto its own line ("... dalam\nPasal 3\nayat (2)").
            nxt = next((l.strip() for l in lines[i + 1:i + 3] if l.strip()), "")
            # so does a regulation that amends several others, at the first words of each of its own articles
            resumes = resumes or no and str(no[0] - 1) in {a["no"] for a in articles} and _AMENDS_NEXT.match(nxt)
            before = next((l.strip() for l in reversed(lines[max(0, i - 3):i]) if l.strip()), "")
            if (no is None or nxt.startswith("ayat") or (articles and no[0] < last[0] - 1 and not no[1] and not resumes)
                    or (loose or m.group(1) != f"{no[0]}{no[1]}") and _MID_SENTENCE.search(before)):
                if cur is not None:
                    cur["text"].append(line)
                continue
            if no == last and cur is not None:
                # headers are printed in capitals: no small letters means that nothing of the article has come yet
                if len(re.sub(r"[^a-z]", "", " ".join(cur["text"]))) < 25:
                    cur["text"], cur["chapter"] = [], chapter  # the heading at the foot of a page and again on the next
                    continue
                if ahead[:1] == [last[0] + 2] and [a["no"] for a in articles] == [str(k + 1) for k in range(last[0])]:
                    no = last[0] + 1, ""  # printed as "Pasal 25" where 26 stands
            cur = {"no": f"{no[0]}{no[1]}", "chapter": chapter, "text": []}
            articles.append(cur)
            last = no
            continue
        if cur is None:
            preamble.append(line)
        else:
            cur["text"].append(line)
    for a in articles:
        a["text"] = reflow("\n".join(a["text"]))
    # the closing formula ("Peraturan ... mulai berlaku ... Ditetapkan di Jakarta") trails the last article
    if articles:
        tail = re.split(r"\n(?=Agar setiap orang mengetahuinya|Ditetapkan di )", articles[-1]["text"], maxsplit=1)
        if len(tail) == 2:
            articles[-1]["text"] = tail[0].strip()
            closing = [tail[1]] + closing
    return {"preamble": reflow("\n".join(preamble)), "articles": articles, "closing": "\n".join(closing)[:4000]}


def annex_law(text):
    """Articles of the Perppu that a "Penetapan Perppu ... menjadi Undang-Undang" law enacts. The law itself has
    two articles; the rules sit in its annex, after its elucidation: "LAMPIRAN ... MEMUTUSKAN: ... Pasal 1"."""
    lines = [l.strip() for l in text.split("\n")]
    start = next((i for i, l in enumerate(lines) if l.startswith("MEMUTUSKAN")), None)
    stop = next((i for i, l in enumerate(lines) if start is not None and i > start and STOP.match(l)), None)
    annex = next((i for i, l in enumerate(lines) if stop is not None and i > stop and l.startswith("MEMUTUSKAN")), None)
    if annex is None:
        return []
    arts = split_articles("\n".join(lines[annex:]))["articles"]
    if not arts or arts[0]["no"] != "1":  # an amending Perppu restates articles of another law, not its own
        return []
    return [{**a, "chapter": "LAMPIRAN" + (f" · {a['chapter']}" if a["chapter"] else "")} for a in arts]


def reflow(t):
    """Join PDF line wraps but keep ayat "(1)", list "a." and "1." items on their own lines."""
    out = []
    for line in t.split("\n"):
        line = line.strip()
        if not line:
            continue
        starts_item = re.match(r"^(\(\d+[a-z]?\)|[a-z]\.|\d+\.|[a-z]\)|\d+\))\s", line)
        if out and not starts_item and not out[-1].endswith((":", ";")):
            out[-1] += " " + line
        else:
            out.append(line)
    return "\n".join(out)


# ---------------------------------------------------------------- amendments

# The amended rule is named after the last "ketentuan dalam" before "diubah sebagai berikut:". An earlier one, in the
# considerations or an article, belongs to another sentence and must not start the match.
AMEND_HEAD = re.compile(
    r"(?:Beberapa\s+)?ketentuan\s+dalam\s+(?P<target>(?:(?!ketentuan\s+dalam\s).)+?)\s+"
    r"(?:diubah|diubah\s+dan\s+ditambah)\s+sebagai\s+berikut\s*:",
    re.I | re.S)
# An omnibus opens one such head per rule it amends ("Pasal 3  Beberapa ketentuan dalam Undang-Undang Nomor 7 ...").
OPENING = re.compile(r"\bbeberapa\s+ketentuan\s+dalam\s+(?=(?:Lampiran\b[^.;]{0,80}?\s)?(?:Undang-Undang|Peraturan|Keputusan)\b)", re.I)
OCR_DIGITS = str.maketrans("OoIl", "0011")


def named_rule(text):
    """Id of the rule named first in `text`, or None when its number is unreadable: the next number would be another
    rule's. OCR prints zeros and ones as letters ("Nomor 29 Tahun 2O2l")."""
    t = re.sub(r"\b(Nomor|Tahun)(\s+)([0-9][0-9OoIl]*)(?=[\s/,.;)]|$)",
               lambda m: m.group(1) + m.group(2) + m.group(3).translate(OCR_DIGITS), text[:400], flags=re.I)
    m = CITE.search(t)
    if not m or re.search(r"\bnomor\b", t[:m.start()], re.I):
        return None
    return next(iter(extract_citations(m.group(0))), None)


def amended_rules(text):
    """Distinct rules whose articles `text` amends: a citation, or the opening words when the number is unreadable."""
    starts = [m.end() for m in OPENING.finditer(text)]
    out = []
    for s, nxt in zip(starts, starts[1:] + [len(text)]):
        head = text[s:min(nxt, s + 3000)]
        if not re.search(r"sebagai\s+ber", head, re.I):
            continue  # a consideration: "bahwa beberapa ketentuan dalam ... perlu disesuaikan"
        key = named_rule(head) or re.sub(r"\W+", "", head.lower())[:50]
        if key not in out:
            out.append(key)
    return out


ITEM = re.compile(r"(?:^|\n)[\dlIO]{1,3}\.\s+(?=(?:Ketentuan|Di\s+antara|Pasal|BAB|Lampiran|Penjelasan|Judul|Diantara|Setelah|Ketentuan))"
                  # an instruction whose number the scan lost (PP 40/2026's second one), after a finished sentence or a page header
                  r"|(?<=[.:;])\s*(?:\n(?-i:[^a-z\n])*)*\n(?=Ketentuan\s[^.:]{0,160}?\bPasal\s+\S+[^.:]{0,160}?\b(?:diubah|dihapus|ditambah\w*|disisipkan)\b"
                  r"|Pasal\s+\S+\s+dihapus\.?\s*\n)|\n(?=(?-i:Di)\s*antara\s+(?:Pasal|ayat|huruf|angka|Bab|Bagian|Paragraf)\s[^.:]{0,120}?\bdisisipkan\b)", re.I)
OP_MODIFY = re.compile(r"Ketentuan\b.*?Pasal\s+(\d+[A-Z]?)\b.*?diubah", re.I | re.S)
OP_MODIFY_TARGET = re.compile(r"sehingga\s+Pasal\s+(\d+[A-Z]?)\s+berbunyi", re.I)
OP_INSERT = re.compile(r"(?:Di\s*antara|Setelah)\s+Pasal\s+(\d+[A-Z]?)(?:\s+dan\s+Pasal\s+(\d+[A-Z]?))?\s+disisipkan\s+(?:\d+\s*\([a-z ]+\)\s*)?pasal,?\s+yak(?:ni|itu)\s+(.+?)\s+sehingga", re.I | re.S)
OP_DELETE = re.compile(r"^(?:Ketentuan\s+)?((?:Pasal\s+\d+[A-Z]*(?:\s*,\s*|\s+)(?:dan\s+)?)+)dihapus", re.I)
# "Ketentuan . . ." at the foot of a page announces the next instruction; the page header follows it
CATCHWORD = re.compile(r"(?:Ketentuan|Di\s*antara|Penjelasan|Setelah|Pasal(?:\s+\S+)?)?[\s.,…]*(?:\n(?-i:[^a-z\n])*)*", re.I)
VERB = re.compile(r"di\s*ubah|\bdi\s*h\w+|di\s*sisip|di\s*tambah|di\s*ganti|berbunyi|berikut|\btetap\b", re.I)
OP_ANNEX = re.compile(r"Lampiran", re.I)


def clean_refs(instruction):
    """The article numbers an instruction names, as digits: "Pasal 2O" is 20, but 69O after 69N stays."""
    last = (0, "")

    def fix(m):
        nonlocal last
        token = m.group(1)  # "278A, 2788, 278C": no law has article 2788
        no = article_no(token, last, (last[0] + 1,) if len(token) == 4 and last[1] else ()) or next(iter(_readings(token)), None)
        last = no or last
        return f"Pasal {no[0]}{no[1]}" if no else m.group(0)
    return re.sub(r"\bPasal\s+(?![IVXL]+\b)([\dOoQUlIiLtrTSs]{1,4}(?:A?[A-Z]?|E[}lIt]))(?=[\s,.;:)^]|$)", fix, instruction)


def parse_amendment(text):
    """Parse "Pasal I" of an amending regulation into operations.

    Returns {"target_text": str, "omnibus": bool, "ops": [{"op": modify|insert|delete|other, "pasal": [..],
    "new_text": str, "instruction": str}]}
    """
    m = AMEND_HEAD.search(text)
    if not m:
        return None
    body = text[m.end():]
    # the closing formula too: where a scan spoils "Pasal II", the elucidation would be read as new text
    end = re.search(r"\n\s*(?:Pasal\s+II\s*\n|Agar\s+setiap\s+orang\s+mengetahui|Ditetapkan\s+di\s)", body)
    if end:
        body = body[:end.start()]
    target_text = re.sub(r"\s+", " ", m.group("target"))

    body = ":\n" + body

    def listed(at):  # "1. Pasal 69 ayat (1);" belongs to a list in the new text of an article: nothing is done to it
        head = body[at:at + 600]
        return ((head[:1].islower() or re.match(r"Pasal|Lampiran|Setelah", head, re.I)) and not re.match(r"Pasal(?:\s+\S+)?\s*\.\s*\.", head, re.I)
                and not VERB.search(re.split(r";|[.:]\s", head, maxsplit=1)[0]))

    items = [mm for mm in ITEM.finditer(body) if not listed(mm.end())]
    chunks = [body[mm.end():nxt].strip() for mm, nxt in zip(items, [mm.start() for mm in items[1:]] + [len(body)])]
    ops = []
    for ch in chunks:
        if CATCHWORD.fullmatch(ch):
            continue
        instr, _, rest = ch.partition("\n")
        # instruction sentences can wrap across lines; they end with "berikut:" or a full stop
        ins_m = re.match(r"(.+?(?:sebagai\s+berikut\s*:|dihapus\b(?!\s*,?\s*(?:sehingga|dan|serta|di\s*antara|ketentuan)\b)\.?|bagian\s+tidak\s+terpisahkan\s+dari\s+Peraturan[^.]*\.))\s*(.*)$", ch, re.S | re.I)
        instruction = clean_refs(re.sub(r"\s+", " ", ins_m.group(1)) if ins_m else re.sub(r"\s+", " ", instr))
        new_block = ins_m.group(2) if ins_m else rest
        parsed = split_articles(new_block)["articles"] if new_block else []
        if OP_DELETE.match(instruction):
            ops.append({"op": "delete", "pasal": re.findall(r"\d+[A-Z]*", OP_DELETE.match(instruction).group(1)), "instruction": instruction})
        elif (mi := OP_INSERT.search(instruction)):
            names = re.findall(r"Pasal\s+(\d+[A-Z]?)", mi.group(3))
            ops.append({"op": "insert", "after": mi.group(1), "pasal": names or [a["no"] for a in parsed],
                        "articles": parsed, "instruction": instruction})
        elif (mm2 := OP_MODIFY.search(instruction)):
            tgt = OP_MODIFY_TARGET.search(instruction)
            ops.append({"op": "modify", "pasal": [tgt.group(1) if tgt else mm2.group(1)], "articles": parsed,
                        "instruction": instruction})
        elif parsed and re.search(r"disisipkan|ditambahkan", instruction, re.I):
            ops.append({"op": "insert", "after": None, "pasal": [x["no"] for x in parsed], "articles": parsed,
                        "instruction": instruction})
        elif parsed and re.search(r"\bberbunyi\b", instruction, re.I):  # "d iubah", "cliubah": the new text is there
            ops.append({"op": "modify", "pasal": [x["no"] for x in parsed], "articles": parsed, "instruction": instruction})
        else:
            kind = "annex" if OP_ANNEX.search(instruction[:40]) else "other"
            ops.append({"op": kind, "pasal": [a["no"] for a in parsed], "articles": parsed,
                        "instruction": instruction, "raw": new_block[:3000]})
    return {"target_text": target_text, "omnibus": len(amended_rules(text)) > 1, "ops": ops}


if __name__ == "__main__":
    assert named_rule("Peraturan Pemerintah Nomor 29 Tahun 2O2l tentang Penyelenggaraan Bidang Perdagangan") == "PP-2021-29"
    # the first number is unreadable: the next one is an earlier amendment, not the amended rule
    assert named_rule("Undang-Undang Nomor T Tahun 1983 sebagaimana telah diubah dengan Undang-Undang Nomor 36 Tahun 2008") is None
    one = "Menimbang: ketentuan dalam Undang-Undang Nomor 6 Tahun 2023; Pasal I Beberapa ketentuan dalam Peraturan " \
          "Pemerintah Nomor 41 Tahun 2021 tentang Kawasan diubah sebagai berikut: 1. Pasal 5 dihapus."
    assert named_rule(parse_amendment(one)["target_text"]) == "PP-2021-41" and not parse_amendment(one)["omnibus"]
    two = one + " Pasal 2 Beberapa ketentuan dalam Undang-Undang Nomor 8 Tahun 1983 tentang PPN diubah sebagai berikut: 1. x"
    assert parse_amendment(two)["omnibus"]
    law = "MEMUTUSKAN:\nPasal 1\nPerppu ditetapkan.\nPasal 2\nBerlaku.\nPENJELASAN\numum\nLAMPIRAN\nMEMUTUSKAN:\nBAB I\nUMUM\n" \
          "Pasal 1\nDalam Perppu ini:\nPasal 2\nAsas.\nPENJELASAN\nx"
    assert [(a["no"], a["chapter"]) for a in annex_law(law)] == [("1", "LAMPIRAN · BAB I UMUM"), ("2", "LAMPIRAN · BAB I UMUM")]
    body = lambda heads, tail="": "MEMUTUSKAN:\n" + "\n".join(f"Pasal {h}\nisi {i}" for i, h in enumerate(heads)) + tail
    nos = lambda t: [a["no"] for a in split_articles(unglue(t))["articles"]]
    assert nos(body(["8", "9", "1O", "l1", "12", "12A", "12B", "2OA"])) == ["8", "9", "10", "11", "12", "12A", "12B", "20A"]
    assert nos(body(["69M", "69N", "69O", "69P"])) == ["69M", "69N", "69O", "69P"]  # inserted articles, not 690
    assert nos(body(["16", "16A", "168", "16C", "17", "18"])) == ["16", "16A", "16B", "16C", "17", "18"]
    assert nos(body([str(n) for n in (121, 122, 123, 724, 125, 126, 127, 128, 129)]))[3] == "124"
    assert nos(body(["6", "5", "4", "3", "2"])) == ["6", "5", "4", "3", "2"]  # a page whose text layer runs backwards
    assert nos(body(["3M", "3N", "30", "3P", "4", "5"])) == ["3M", "3N", "3O", "3P", "4", "5"]
    lost = "Beberapa ketentuan dalam Peraturan Pemerintah Nomor 5 Tahun 2020 diubah sebagai berikut:\n1. Ketentuan Pasal 7 diubah " \
           "sehingga berbunyi sebagai berikut:\nPasal 7\nisi.\n- 3 -\nPRESIDEN\nREPUBLIK INDONESIA\nKetentuan ayat (4) Pasal 48 diubah " \
           "sehingga berbunyi sebagai berikut:\nPasal 48\nisi"
    assert [(o["op"], o["pasal"], o["instruction"][:9]) for o in parse_amendment(lost)["ops"]] == [("modify", ["7"], "Ketentuan"), ("modify", ["48"], "Ketentuan")]
    gone = "Beberapa ketentuan dalam Peraturan Pemerintah Nomor 5 Tahun 2020 diubah sebagai berikut:\n1. Ketentuan Pasal 7 dihapus.\n" \
           "2. Pasal 8, Pasal 9, dan Pasal 10A dihapus.\n3. Ketentuan ayat (2) Pasal 11 dihapus sehingga Pasal 11 berbunyi sebagai berikut:\n" \
           "Pasal 11\nSanksi untuk pelanggaran:\n1. Pasal 3 ayat (1); dan\n2. Pasal 4.\n4. Ketentuan . . .\nPRESIDEN\nlO. Ketentuan Pasal 12 dihapus."
    ops = parse_amendment(gone)["ops"]
    assert [(o["op"], o["pasal"]) for o in ops] == [("delete", ["7"]), ("delete", ["8", "9", "10A"]), ("modify", ["11"]), ("delete", ["12"])]
    assert "Pasal 4" in ops[2]["articles"][0]["text"]
    heads = "MEMUTUSKAN:\nBAB X\nASING\nPasal 1\na\nBABXI...\nREPUBLIK INDONESIA\nBAB xI\nHUBUNGAN KERJA\nPasal 2\nb\nBAB XVII\nPEMBINAAN\n" \
            "Pasal 3\nc\nBAB XVII\nPENGAWASAN\nPasal 4\nd\nBAB xlX\nPEI{YIDIKAN\nPasal 5\ne\nBAB XX\nPIDANA\nPasal 6\nf\nBAB XXHI\nPENUTUP\nPasal 7\ng"
    assert [a["chapter"] for a in split_articles(heads)["articles"]] == [
        "BAB X ASING", "BAB XI HUBUNGAN KERJA", "BAB XVII PEMBINAAN", "BAB XVIII PENGAWASAN", "BAB XIX PEI{YIDIKAN", "BAB XX PIDANA", "BAB XXI PENUTUP"]
    resumed = ["106", "107", "108", "109A", "23", "24", "25", "26", "27", "28"]
    assert nos(body(resumed)) == resumed
    assert nos(body(["1", "2"], "\nPENJEI,ASAN\nPasal 3\nCukup jelas.")) == ["1", "2"]
    assert nos("MEMUTUSKAN:\nPasal 5\nisi\n2023, No.526 -4Pasal 6\nisi\n-t7Pasal 7\nisi dalamPasal 9") == ["5", "6", "7"]
    assert clean_refs("Di antara Pasal 2O dan Pasal 21 disisipkan 1 pasal, yakni Pasal 2OA") == "Di antara Pasal 20 dan Pasal 21 disisipkan 1 pasal, yakni Pasal 20A"
    assert clean_refs("yakni Pasal 69M, Pasal 69N, dan Pasal 69O; Pasal I angka 2") == "yakni Pasal 69M, Pasal 69N, dan Pasal 69O; Pasal I angka 2"
    assert clean_refs("yakni Pasal 278A, Pasal 2788, Pasal 278N, Pasal 2780") == "yakni Pasal 278A, Pasal 278B, Pasal 278N, Pasal 278O"
    assert clean_refs("Pasal 5 dan Pasal 58") == "Pasal 5 dan Pasal 58"
    lost = "Beberapa ketentuan dalam Peraturan Pemerintah Nomor 42 Tahun 2024 diubah sebagai berikut:\nKetentuan Pasal 160 diubah sehingga " \
           "berbunyi sebagai berikut:\nPasal 160\n(4) Dihapus.\nKetentuan Pasal 161 diubah sehingga berbunyi sebagai\nberikut:\nPasal 161\n(1) x"
    assert [(o["op"], o["pasal"]) for o in parse_amendment(lost)["ops"]] == [("modify", ["160"]), ("modify", ["161"])]
    print("articles ok")
