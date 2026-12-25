"""Split regulation text into chapters (BAB) and articles (Pasal), and parse
amendment instructions of "Perubahan atas ..." regulations.
"""
import re

from figures import far_apart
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
PARSE_VERSION = 3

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


_SUFFIXES = [c for c in map(chr, range(65, 91))] + ["A" + chr(c) for c in range(65, 91)]


def _readings(token):
    """The (number, suffix) pairs a heading number can stand for, fewest letters first: "2OA" is 20A, "1O" 10 or 1O."""
    token = re.sub(r"E[}lIt]$", "B", token)
    out = []
    for k in range(3):
        num, suffix = token[:len(token) - k], token[len(token) - k:]
        if num and all(c in _DIGIT for c in num) and re.fullmatch(r"A?[A-Z]?", suffix):
            out.append((int("".join(_DIGIT[c] for c in num)), suffix))
    return out


def article_no(token, last, ahead=(), heading=True):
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
    if heading and m and m.group(2) in ("O", "I") and int(m.group(1)) == last[0] + 1 >= 10:
        return last[0] + 1, ""  # "110O" after 109: a stray mark, for 110-O would need 110-N before it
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
    if c[-1] in "OIl" and re.fullmatch(rf"[A-Za-z]{{3,6}}{last[0] + 1}", c[:-1]) and (due is None or due > last[0] + 1):
        return last[0] + 1, ""  # "Pasa!l 331I" after 330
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


_LOOKS = str.maketrans("OoQUDlIi|!jJLtrZzSs$GTBg", "000001111111111225556789")
_NOT_PASAL = re.compile(r"(?i)pada|para|pasar|pajak|pusat|pasca|papan|perda|paket|pukul|pidana")


def heading_token(line):
    """What stands for the number in a line that looks like the heading of an article, however the scan spoiled it:
    "l13" in "Pasal l13 |", "331I" in "Pasa!l 331I", "105" in "BPasal 105". None for any other line."""
    line = line.strip()
    if len(line) > 18 or re.search(r"\. ?\.|…", line) or PASAL_ROMAN.match(line):  # "Pasal 9 ..." at the foot of a page
        return None
    for s in (re.sub(r"\s+[^\w\s]$|(?<=\w)[^\w\s.,;:$!|]$", "", line), line):
        m = (re.fullmatch(r"\W{0,3}(\S{4,7}|\S{2,5} \S{1,3})\s+([^\s.,;:]{1,6}(?:\s\w{1,2})?)", s)
             or re.fullmatch(r"(Pasa[lIi1J!|])(\d{1,4}[A-Z]?)", s))
        word = re.sub(r"^\w{0,2}(?=[PF])", "", re.sub(r"[^A-Za-z0-9]", "", m[1])) if m else ""
        if (word[:1] in tuple("PpF") and far_apart(word, "Pasal") <= 2 and not _NOT_PASAL.fullmatch(word)
                or re.fullmatch(r"a[s5]a[lIi1]", word) and not line[0].isalnum()):  # "” asal 68"
            return m[2].replace(" ", "")
    return None


def fill_gaps(lines):
    """Between "Pasal 125" and "Pasal 127" the one other line that looks like a heading is Pasal 126, whatever the scan
    made of its number: "Pasal 129", "Pasal 1Z6", "Pasal l26 |". So too for up to six in a row. Changes `lines`."""
    # a law that amends others puts their articles between its own, in no order that can be relied on
    restates = any(re.search(r"sehingga\s+(?:menjadi\s+)?berbunyi", l) for l in lines)

    def stands_alone(i):  # not a reference that the end of a line cut off
        before = next((l.strip() for l in reversed(lines[max(0, i - 4):i]) if l.strip()), "")
        below = next((l.strip() for l in lines[i + 1:i + 4] if l.strip()), "")
        return not _MID_SENTENCE.search(before) and re.match(r"[(A-Z0-9\[{]", below)

    def stands_for(i, token, number, n, gap):
        if token[-1] in ".,:;":
            return token[:-1] == str(n)
        if re.fullmatch(rf"\W*P\w{{3,5}}\s*{n}\s*(?:\. ?\.|\u2026).*", next((l.strip() for l in reversed(lines[max(0, i - 3):i]) if l.strip()), "")):
            return True  # the foot of the page before announces it: "Pasal 323 ..."
        if restates and number is not None and number != n:
            return False
        inserted = re.fullmatch(r"([\dOolIi|]+)[A-Z]{1,2}", token)  # "12A" between 11 and 13 is an article of its own
        if inserted and abs(int(inserted[1].translate(_LOOKS)) - n) <= gap:
            return False
        far = min(far_apart(token, str(n)), far_apart(token.translate(_LOOKS), str(n)))
        return far <= 1 or gap == 1 and number is None and far <= 2 <= len(str(n))

    for stops in (False, True):  # "Pasal 101." is as a rule the end of a sentence: counted only where 101 is still missing
        heads = []  # line, number where it can be read, what stands for the number
        for i, raw in enumerate(lines):
            m = re.fullmatch(r"\s*Pasal\s+(\d+)\s*([.,:;]?)\s*", raw)
            token = m[1] + m[2] if m else heading_token(raw)
            if token and (stops or token[-1] not in ".,:;"):
                heads.append((i, int(m[1]) if m and not m[2] else None, token))

        def follows(k, n, way):  # one of the next headings in that direction carries on from n
            near = heads[k + 1:k + 4] if way > 0 else heads[max(0, k - 3):k]
            return any(x == n + way for _, x, _ in near)
        for k in range(len(heads)):
            a = heads[k][1]
            for gap in range(1, 7) if a is not None else ():
                q = k + gap + 1
                if q >= len(heads) or heads[q][1] != a + gap + 1 or not (a == 1 or follows(k, a, -1) or follows(q, a + gap + 1, 1)):
                    continue
                due = [(i, token, number, a + 1 + j) for j, (i, number, token) in enumerate(heads[k + 1:q])]
                held = [token.translate(_LOOKS) for _, token, _, _ in due]
                if any(h != str(n) and h.isdigit() and a < int(h) <= a + gap and held[int(h) - a - 1] != h for h, (*_, n) in zip(held, due)):
                    break  # 89, 87, 88 between 86 and 90: pages in the wrong order, every number is right
                if held[0] == str(a) and len(re.sub(r"[^a-z]", "", " ".join(lines[heads[k][0] + 1:due[0][0]]))) < 40:
                    break  # the heading at the foot of a page and again on the next
                if any(token[-1] in ".,:;" and any(x == n for _, x, _ in heads[q:q + 4]) for _, token, _, n in due):
                    break  # "Pasal 16." announces the next page, whose layer holds "Pasal 17" before "Pasal 16"
                if all(stands_alone(i) and stands_for(i, token, number, n, gap) for i, token, number, n in due):
                    for j, (i, _, _, n) in enumerate(due):
                        lines[i], heads[k + 1 + j] = f"Pasal {n}", (i, n, str(n))
                break
    return lines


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
    lines[:stop] = fill_gaps(lines[:stop])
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


# "sebagaimana dimaksud pada ayat" at the end of a line: the "(1)" below it is no new paragraph
_REFERS = re.compile(r"\bayat(?:\s\(\S{1,3}\),?\s(?:dan|atau|dan/atau|sampai\sdengan))?$", re.I)


def reflow(t):
    """Join PDF line wraps but keep ayat "(1)", list "a." and "1." items on their own lines."""
    out = []
    for line in t.split("\n"):
        line = line.strip()
        if not line:
            continue
        starts_item = re.match(r"^(\(\d+[a-z]?\)|[a-z]\.|\d+\.|[a-z]\)|\d+\))\s", line) and not (
            out and line[0] == "(" and _REFERS.search(out[-1][-60:]))
        if out and not starts_item and not out[-1].endswith((":", ";")):
            out[-1] += " " + line
        else:
            out.append(line)
    return "\n".join(out)


# ---------------------------------------------------------------- amendments

# The amended rule is named after the last "ketentuan dalam" before "diubah sebagai berikut:". An earlier one, in the
# considerations or an article, belongs to another sentence and must not start the match. Text layers split words
# ("Beberapa k etentuan"), and some openings leave these out ("Pasal I  Peraturan ... diubah sebagai berikut:").
def _loose(words):
    return r"\s+".join(r"[\s.]?".join(w) for w in words.split())


_IN, _CHANGED = _loose("ketentuan da") + r"\s?[li1]\s?a\s?m", _loose("diubah")
_FOLLOWS = _loose("sebaga") + r"\s?[a-z]\s*[bh]\s?[ec]\s?r\s?[il1]\s?k\s?\S{1,3}\s?t"  # also "sebagaiberikut", "sebagar herikut", "berikr.rt"
AMEND_HEAD = re.compile(
    rf"(?:(?:Beberapa\s+)?{_IN}\s+(?P<target>(?:(?!{_IN}\s|MEMUTUSKAN).)+?)"
    rf"|\n\s*Pasal\s*[I1l]\s*\n\s*(?P<rule>(?:Undang|Peraturan|Keputusan)(?:(?!\n\s*Pasal\s*(?:II|\d)).){{20,6000}}?))"
    rf",?\s*{_CHANGED}(?:\s+dan\s+ditambah)?\s+{_FOLLOWS}\s*:", re.I | re.S)
# One article only: "Pasal I  Ketentuan Pasal 18A dalam Peraturan Pemerintah Nomor 36 Tahun 2023 ... diubah sehingga ..."
AMEND_ONE = re.compile(
    rf"\n\s*Pasal\s*[I1l]\s*\n\s*(?P<ins>(?:{_loose('Ketentuan')}|Di\s*antara)\b(?!\s+dalam\s+Lampiran)[^.;:]{{0,160}}?\bPasal\s*\d"
    rf"(?:(?!\n\s*Pasal\s*(?:II\b|\d+[A-Z]?\s*\n)).){{10,6000}}?{_FOLLOWS}\s*:)", re.I | re.S)
# An omnibus opens one such head per rule it amends ("Pasal 3  Beberapa ketentuan dalam Undang-Undang Nomor 7 ...").
OPENING = re.compile(rf"\bbeberapa\s+{_IN}\s+" r"(?=(?:Lampiran\b[^.;]{0,80}?\s)?(?:Undang-Undang|Peraturan|Keputusan)\b)", re.I)
OCR_DIGITS = str.maketrans("OoIl", "0011")


def digits(text):
    """OCR prints zeros and ones as letters ("Nomor 29 Tahun 2O2l")."""
    return re.sub(r"\b(Nomor|Tahun)(\s+)([0-9][0-9OoIl]*)(?=[\s/,.;)]|$)",
                  lambda m: m.group(1) + m.group(2) + m.group(3).translate(OCR_DIGITS), text, flags=re.I)


def named_rule(text):
    """Id of the rule named first in `text`, or None when its number is unreadable: the next number would be another
    rule's."""
    t = digits(text[:400])
    m = CITE.search(t)
    if not m or re.search(r"\bnomor\b", t[:m.start()], re.I):
        return None
    return next(iter(extract_citations(m.group(0))), None)


def earlier_amendments(target_text):
    """Ids of the amendments that the opening of an amending rule says came before it: "... sebagaimana telah beberapa
    kali diubah dengan Peraturan ...: a. Nomor 15 Tahun 2019 tentang Perubahan ...; b. Nomor 27 Tahun 2020 ..."."""
    m = re.search(r"\btelah\s+(?:\w+\s+){0,3}?(?:diubah|mengalami\s+perubahan)\b.*?\bdengan\s+(.+)", digits(target_text), re.I | re.S)
    if not m:
        return []
    t = re.sub(r"\([^()]*\)?", " ", m.group(1))  # "(Berita Negara ... Tahun 2019 Nomor 779)"
    form = re.sub(r"\s*:\s*(?:a|1)\.\s*$", "", re.split(r"\bNomor\b", t, maxsplit=1, flags=re.I)[0])
    number = r"\bNomor\s+(?:PER-?\s?)?(\d+)\s?(?:/[^\s,;()]*?/(\d{4})\b|(?:/[^\s,;()]+)?\s+Tahun\s+(\d{4})\b)"
    found = [re.search(number, re.split(r"\btentang\b", part, maxsplit=1, flags=re.I)[0], re.I) for part in t.split(";")]
    found += re.finditer(number + r"\s+tentang\s+Perubahan", t, re.I)
    ids = [next(iter(extract_citations(f"{form} Nomor {x[1]} Tahun {x[2] or x[3]}")), None) for x in found if x]
    return list(dict.fromkeys(i for i in ids if i))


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


# "2024, No.28 -44. Ketentuan" is page 4, then item 4; "1 1.", "1.0.", "2t." and "l3T." are 11, 10, 21 and 137.
_NO = r"(?:(?:\d{4}, ?No\.? ?\d+ ?)?- ?[\dt]\d{1,4}|[\dlLIO](?:[ .]?[\dlIOrtTS]){0,2})"
_ET = r"\s?e\s?t(?!er)\S[\w€ ]{3,7}(?:\b|(?<=n)(?=ayat|huruf|angka|Pasal))"  # "K etentuan", "Ket€ntuan", "Ketenhran", "Ketentuanayat"
_KET = rf"(?-i:K){_ET}"  # "Pasal 25 diubah dan / ketentuan Pasal 25 ayat (4) dihapus" is one instruction
# what is done to an article: "Pasal16dihapus", "Pasul 39 dihapu a"; not "Pasal 26C Verifikasi ... dilakukan"
_DONE = r"(?:\b|(?<=[\dIVX]))(?:d\s?i\s?(?:hap|h\w{2,6}\s*\.|ubah|sisip|tambah|ganti)|tetap\b)"
ITEM = re.compile(rf"(?:^|\n){_NO}(?:\s?\.\s*|- (?=K|Di))(?=K{_ET}|D\s?[il][.\s]*antara|Pas\w{{1,2}}(?=(?:\s*\S+)?\s*\.\s?\.|\s*\S[^.:;]{{0,200}}?{_DONE})"
                  rf"|BAB|(?:B[ae]gian|Paragraf|Dalam\s+Ba\w+)[^.:;]{{0,80}}?{_DONE}|(?:Me(?:ngubah|nambah\w*|ngganti|nghapus)\s+)?Lampiran|Penjelasan|Judul|Setelah)"
                  # no number: a sentence that says which article it changes and that the new wording follows
                  rf"|\n(?-i:[^a-z\n]){{0,12}}?(?=(?:{_KET}|(?-i:S)etelah)\s(?:[^.:]|berikut\s*:){{0,200}}?\bPas\S{{0,2}}\s?\S+(?:[^.:]|berikut\s*:){{0,300}}?"
                  r"\b(?:di\s?ubah|dihapus|ditambah\w*|disisipkan)\b[^.:]{0,300}?\bberbunyi\b)"
                  # or one that needs no new wording, after a finished sentence or a page header
                  rf"|(?<=[.:;])\s*(?:\n(?-i:[^a-z\n])*)*\n(?={_KET}\s[^.:]{{0,160}}?\bPasal\s+\S+[^.:]{{0,160}}?\b(?:diubah|dihapus|ditambah\w*|disisipkan)\b"
                  r"|Pasal\s+\S+\s+dihapus\.?\s*\n|Penjelasan\s+Pasal\s[^.:]{0,160}?\bdiubah\b|Judul\s+(?:BAB|Bagian|Paragraf)\s[^.:]{0,100}?\bdiubah\b|Dalam\s+Bagian\s[^.:]{0,100}?\bditambahkan\b)"
                  r"|\n\d{1,3}\s+(?=Pasal\s+\S+\s+dihapus\.?\s*\n)"
                  r"|\n(?:\d{1,3}\s+|\$\d\.\s*|-\s*)?(?=(?-i:Di)\s*antara\s+(?:Pasal|ayat|huruf|angka|Bab|Bagian|Paragra\w)\s?[^.:]{0,120}?\bdi(?:sisip|tambah)kan\b)", re.I)
# instructions before the opening or after the closing article: the text layer holds the pages out of order (Perpres 89/2025)
STRAY = re.compile(rf"\n\s*{_NO}\s?\.\s*(?:K{_ET}|D\s?[il][.\s]*antara|Pasal\s*\d)[^.:;]{{0,260}}?\b(?:diubah|disisipkan|dihapus|berbunyi)", re.I)
# an instruction ends with "berikut:" or a full stop and can wrap across lines; "ayat (1) dihapus, ayat (2) diubah ..." goes on
INSTRUCTION = re.compile(rf"(.+?(?:{_FOLLOWS}\s*:|berbunyi\s*:|berbunyi\s+sebagai(?=\s*\n\s*Pasa)"
                         r"|dihapus\b(?!\s*,|\s*(?:sehingga|dan|serta|di\s*antara|ketentuan)\b)\.?"
                         r"|bagian\s+tidak\s+terpisahkan\s+dari\s+Peraturan[^.]*\.))\s*(.*)$", re.S | re.I)
# where new articles go: "di antara Pasal 97 dan Pasal 98 disisipkan", "setelah Pasal 35 ditambahkan"
BETWEEN = re.compile(r"(?:di\s?antar\w|setelah)\s+(?:ketentuan\s+)?Pasal\s*(\d+[A-Z]{0,2})\b(?!\s*(?:ayat|huruf|angka))"
                     r"(?:\s*(?:,|dan|dengan)\s*(?:Pasal\s*)?\d+[A-Z]{0,2}\b)?", re.I)
OP_DELETE = re.compile(r"^(?:Ketentuan\s+)?((?:Pasal\s*\d+[A-Z]*(?:\s*,\s*|\s+)(?:dan\s+)?)+)dih\w{3,8}\b", re.I)
REF = re.compile(r"\bPasal\s*(\d+[A-Z]{0,2})\b")
KEPT = re.compile(r"^Penjelasan|substansi\s+tetap|\btetap\s+dengan\s+peruba", re.I)  # only the elucidation changes
# "Ketentuan . . ." at the foot of a page announces the next instruction; the page header follows it
_AGAIN = re.compile(r"\n[ \t]*(?:[\dlIO]{1,3}\s?\.?\s*)?(Ket.ntuan|Di\s*antara|Setelah|Judul|Penjelasan|Pasal\s+\w+)[ \t]?(?:[.,…][ \t]?){2,}(?![^\n]*\bdi\s?(?:hapus|ubah|sisip))[^\n]{0,30}\n"
                    r"(?:(?![^\n]*\bdi\s?(?:hapus|ubah|sisip))[^\n]{0,40}\n){0,16}?[^\n]{0,8}?(?=\1\b)", re.I)
CATCHWORD = re.compile(r"(?:Ketentuan|Di\s*antara|Penjelasan|Setelah|Pasal(?:\s+\S+)?)?[\s.,…]*(?:\n(?-i:[^a-z\n])*)*", re.I)
VERB = re.compile(r"di\s*ubah|(?:\b|(?<=\d))di\s*h\w+|di\s*sisip|di\s*tambah|di\s*ganti|berbunyi|berikut|\btetap\b", re.I)
OP_ANNEX = re.compile(r"Lampiran", re.I)


def clean_refs(instruction):
    """The article numbers an instruction names, as digits: "Pasal 2O" is 20, but 69O after 69N stays."""
    instruction = re.sub(r"^D\s?[il][.\s]*antar(?=a)", "Di antar", instruction, flags=re.I)
    # "Pasa1 37", "PasaL24", "Pasd 124", "Pasa-l 86", "Pa sal 63", "Pasal, 74", "sehinggaPasa19berbunyi", "PasalT2"
    instruction = re.sub(r"(?:(?<![a-z])|(?<=sehingga)|(?<=\bdan))P\s?a\s?s\s?(?:a\s?(?:-?[lIit!)]|1|d)|ul|d)[-,]?\s?(?=[\dlITOg]{1,3}(?:[A-Z]{0,2}\b|\b|[^\w\s]|berbunyi|di[a-z]))",
                         " Pasal ", instruction, flags=re.I)
    instruction = re.sub(r"(\bPasal \d+[A-Z]{0,2})(?=berbunyi|di[a-z]{4})", r"\1 ", re.sub(r"\s+", " ", instruction)).strip()
    for spoilt, right in ((r"^(Ketentuan Pasal )[Il](?= (?:angka|ayat|huruf|di))", r"\g<1>1"), (r"(\bPasal \d{0,2})g(?=[\dA-Z])", r"\g<1>8"), (r"(\bPasal \d+)\s?/\\", r"\1A"), (r"(\bPasal [\dlI]+)E!", r"\1B"),
                          (r"(\bPasal \d+[A-Z])\.([A-Z])\b", r"\1\2"), (r"\b(antar\w Pasal )[IlL](?= dan\b)", r"\g<1>1")):
        instruction = re.sub(spoilt, right, instruction)  # "6gD" 68D, "35/\" 35A, "73E!" 73B, "3A.J" 3AJ, "antara Pasal I dan Pasal 2"
    for _ in range(3):  # "Pasal 5 B", "Pasal 1 1", "Pasal lT IA"
        instruction = re.sub(r"\bPasal\s+([\dlI][\dlIT]{0,2})\s(\d{1,2}[A-Z]?|[lI]?[A-Z]|[lI])\b(?!\s*\()", r"Pasal \1\2", instruction)
    last = (0, "")

    def fix(m):
        nonlocal last
        token = m.group(1)  # "278A, 2788, 278C": no law has article 2788
        no = article_no(token, last, (last[0] + 1,) if len(token) == 4 and last[1] else (), heading=False) or next(iter(_readings(token)), None)
        last = no or last
        return f"Pasal {no[0]}{no[1]}" if no else m.group(0)
    return re.sub(r"\bPasal\s+(?![IVXL]+\b)([\dOoQUlIiLtrTSs]{1,4}(?:A?[A-Z]?|E[}lIt]))(?=[\s,.;:)^]|$)", fix, instruction)


_ALIKE = str.maketrans("OoQDUIlLiJjt!|ZTASsGbBE", "00000111111111274556688")  # characters a scan mistakes for one another


def alike(a, b):
    return a.translate(_ALIKE) == b.translate(_ALIKE)


def lettered(after, names, seen=()):
    """Articles put in after 112 are 112A, 112B, ..., after 3L 3M, 3N, ...: a scan prints "1121", "1728" or "30" for some.
    `seen` are the headings below the instruction: one of the row that the instruction lost is put back."""
    number, suffix = re.match(r"(\d+)([A-Z]*)", after).groups()
    with_letter = [re.match(r"\d+", n)[0] for n in names if n[-1].isalpha()]
    base = max(set(with_letter), key=with_letter.count) if with_letter else number
    row = [base + s for s in _SUFFIXES if _rank(s) > (_rank(suffix) if number == base else 0)]
    out, at = [], 0
    for n in names:
        fits = [i for i in range(at, len(row)) if row[i] == n] or [i for i in range(at, min(len(row), at + 3)) if alike(row[i], n)]
        if not fits and n.isdigit() and at < len(row) and (n.startswith(base) or with_letter):
            fits = [at]
        if fits:
            n, at = row[fits[0]], fits[0] + 1
        out.append(n)
    return [n for n in row[:at] if n in out or n in seen] + [n for n in out if n not in row[:at]]


def named_articles(block, names, inserted=False):
    """The new text of the articles an instruction names: only these, however the scan prints their headings ("Pasal 1 1",
    "PasaL24", "Pasal 110" for 11O). Any other number at the start of a line is a cross-reference."""
    parsed = split_articles(block)["articles"]
    if [a["no"] for a in parsed] == names:
        return parsed
    found, todo = [], list(names)
    for line in block.split("\n"):
        c = re.sub(r"(?<=\d)\)\s*$", "1", re.sub(r",\{\s*$|/\\\s*$", "A", re.sub(r"E\s?[!}]\s*$", "B", line)))  # "4)" 41, "68,{" 68A, "11E!" 11B
        c = re.sub(r"[^A-Za-z0-9!|]", "", c)
        k = next((i for i, n in enumerate(todo) if len(line.strip()) <= 16 and not re.search(r"\.\s?\.", line)
                  and re.fullmatch(r"[PpF][aeoqA][sSe5](?:[aeou]\w{1,2}|d)", c[:-len(n)]) and c[-len(n):].translate(_ALIKE) == n.translate(_ALIKE)), None)
        if k is not None:
            found.append({"no": todo[k], "chapter": None, "text": []})
            todo = todo[k + 1:]
        elif found:
            found[-1]["text"].append(line)
    if inserted and len(parsed) == len(names) > len(found):  # in the order named: "Pasal 1121" is 112A
        return [{**a, "no": n} for a, n in zip(parsed, names)]
    if sum(a["no"] in names for a in parsed) > len(found):
        return [a for a in parsed if a["no"] in names]
    return [{**a, "text": reflow("\n".join(a["text"]))} for a in found]


def read_op(instruction, block):
    """One instruction and the new text below it."""
    def op(kind, pasal, articles, **more):
        return {"op": kind, "pasal": pasal, "articles": articles, "instruction": instruction, **more}
    if KEPT.search(instruction):
        return op("other", [], [], raw=block[:3000])
    if gone := OP_DELETE.match(instruction):
        return op("delete", re.findall(r"\d+[A-Z]*", gone[1]), [])
    here = [a["no"] for a in split_articles(block)["articles"]]
    # without the place of insertion, and up to "sehingga ..." or the name of the amended rule, which can hold articles too
    place, rest = BETWEEN.search(instruction), BETWEEN.sub(" ", instruction)
    parts = re.split(r"\bsehing\w+|\bUndang-Undang\b|\bPeraturan\b", rest)
    names = list(dict.fromkeys(REF.findall(parts[0])))
    if OP_ANNEX.search(instruction[:40]) or OP_ANNEX.search(parts[0]) and not names:
        return op("annex", [], [], raw=block[:3000])
    names = names or REF.findall(rest)[:1]
    if re.match(r"di\s?antar", instruction, re.I) and any(n[-1].isalpha() for n in names):  # "di antara Pasc=\\121 dan Pasal 22"
        names = [n for n in names if n[-1].isalpha() or n in here]
    adds = BETWEEN.match(instruction) or re.match(r"(?:Di\s*antara|Setelah)\s+(?:Bab|Bagian|Paragraf)\b", instruction, re.I)
    if adds and place and names:
        names = lettered(place[1], names, here)
    elif not adds and len(parts) > 1:  # "... huruf c Pasal 2C diubah, sehingga Pasal 26 berbunyi": what follows below decides
        target = REF.findall(re.split(r"\bberbunyi\b", parts[-1])[0])
        if len(target) == 1 and target != names and not any(n in here for n in names if n != target[0] and alike(n, target[0])):
            if target[0] in here or not any(n in here for n in names):
                names = target + [n for n in names if n != target[0] and n in here]
    if names:
        return op("insert" if adds else "modify", names, named_articles(block, names, bool(adds)))
    parsed = split_articles(block)["articles"]
    if parsed and re.search(r"disisipkan|ditambah|\bberbunyi\b", instruction, re.I):  # a new chapter, or a target the scan spoiled
        nos = [a["no"] for a in parsed]
        if adds and any(n[-1].isalpha() for n in nos):
            nos = lettered("0", nos)
        return op("insert" if adds else "modify", nos, [{**a, "no": n} for a, n in zip(parsed, nos)])
    return op("other", [], [], raw=block[:3000])


def parse_amendment(text):
    """Parse "Pasal I" of an amending regulation into operations.

    Returns {"target_text": str, "omnibus": bool, "ops": [{"op": modify|insert|delete|annex|other, "pasal": [..],
    "articles": [..], "instruction": str}]}
    """
    m = AMEND_HEAD.search(text)
    one = None if m else AMEND_ONE.search(text)
    if not m and not one:
        return None
    body, target_text, omnibus = text[(m or one).end():], m and re.sub(r"\s+", " ", m["target"] or m["rule"]), len(amended_rules(text)) > 1
    # the closing formula too: where a scan spoils "Pasal II", the elucidation would be read as new text
    end = re.search(r"\n\s*(?:Pasal\s+II\s*\n|Agar\s+setiap\s+orang\s+mengetahui|Ditetapkan\s+di\s)", body)
    if m and end and not omnibus and (STRAY.search(text, 0, m.start()) or STRAY.search(body, end.start())):
        return {"target_text": target_text, "omnibus": False, "ops": []}
    if end:
        body = body[:end.start()]
    if one:
        ins = re.sub(r"\s+", " ", one["ins"])
        rule = re.search(r"\b(?:Undang|Peraturan|Keputusan)", ins)
        return {"target_text": ins[rule.start():], "omnibus": omnibus, "ops": [read_op(clean_refs(ins), body.strip())]} if rule else None

    # "7. Ketentuan . . ." at the foot of a page, the header of the next one, then the instruction itself
    body = _AGAIN.sub(lambda c: "\n" if c[1].lower().startswith("pasal") and not re.match(r"Pasal\s+\w+\s+dihapus", c.string[c.end():])
                      else "\n1. ", ":\n" + body)

    def listed(at):  # "1. Pasal 69 ayat (1);", "141. Ketahanan Pangan adalah ..." belong to a list in the new text of an article: nothing is done to them
        head = body[at:at + 600]
        return ((head[:1].islower() or re.match(r"Pasal|Lampiran|Setelah|K(?!\s?e\s?t\s?[ec€]\s?n(?!aga|tera))", head, re.I))
                and not re.match(r"Pasal(?:\s+\S+)?\s*\.\s*\.", head, re.I)
                and not VERB.search(re.split(r";|[.:]\s", head, maxsplit=1)[0]))

    items = [mm for mm in ITEM.finditer(body) if not listed(mm.end())]
    chunks = [body[mm.end():nxt].strip() for mm, nxt in zip(items, [mm.start() for mm in items[1:]] + [len(body)])]
    ops = []
    for ch in chunks:
        if CATCHWORD.fullmatch(ch):
            continue
        ins = INSTRUCTION.match(ch)
        instruction, block = (ins[1], ins[2]) if ins else ch.partition("\n")[::2]
        ops.append(read_op(clean_refs(re.sub(r"\s+", " ", instruction)), block))
    return {"target_text": target_text, "omnibus": omnibus, "ops": ops}


if __name__ == "__main__":
    def headings(*names):
        text = "MEMUTUSKAN:\n" + "".join(f"{n}\nSetiap orang wajib melapor kepada Menteri.\n" for n in names)
        return [a["no"] for a in split_articles(text)["articles"]]
    assert headings("Pasal 1", "Pasal 2", "Pasal 9", "Pasal 4", "Pasal 5") == ["1", "2", "3", "4", "5"]
    assert headings("Pasal 1", "Pasal 2", "Pasal 3 l", "Pasal 4", "Pasal S |", "Pasai $", "Pasal 7") == ["1", "2", "3", "4", "5", "6", "7"]
    assert headings("Pasal 1", "Pasal 2", "Pasal 2A", "Pasal 4", "Pasal 5") == ["1", "2", "2A", "4", "5"]  # 3 is left out
    assert headings("Pasal 11", "Pasal 12", "Pasal l13 |", "Pasal 14", "Pasa!l 1S", "BPasal 16", "Pasal 17") == [str(n) for n in range(11, 18)]
    assert headings("Pasal 108", "Pasal 109", "Pasal 110O") == ["108", "109", "110"]
    assert headings("Pasal 14", "Pasal 15", "Pasal 16.", "Pasal 17", "Pasal 16", "Pasal 18", "Pasal 19") == ["14", "15", "17", "16", "18", "19"]
    assert headings("Pasal 66", "Pasal 67", "\u201d asal 68", "Pasal 69", "Pasal 70.", "Pasal 71") == ["66", "67", "68", "69", "70", "71"]
    assert fill_gaps(["Pasal 3", "A", "Pasal 5", "A", "Pasal 4", "A", "Pasal 6"])[2] == "Pasal 5"
    assert fill_gaps(["Pasal 10", "A", "Pasal 11", "A", "Pasal 1lA", "A", "Pasal 13", "A", "Pasal 14"])[4] == "Pasal 1lA"
    assert fill_gaps(["Pasal 345", "A", "Pasal 346", "A", "Pasal 3547", "Sesuai", "Pasal 292,", "Pasal 348", "A"])[4] == "Pasal 347"
    assert [heading_token(l) for l in ("Paragraf 2", "Pasal 45.", "Pada 12", "Pasal 1 13", "Pasal 27 .")] == [None, None, None, "113", "27"]
    assert reflow("(2) Sanksi sebagaimana dimaksud pada ayat\n(1) berupa:\na. denda, ayat (1) atau\n(2) huruf c;\nb. ayat (3),\nc. izin\n(3) Tiga.") == (
        "(2) Sanksi sebagaimana dimaksud pada ayat (1) berupa:\na. denda, ayat (1) atau (2) huruf c;\nb. ayat (3),\nc. izin\n(3) Tiga.")
    assert named_rule("Peraturan Pemerintah Nomor 29 Tahun 2O2l tentang Penyelenggaraan Bidang Perdagangan") == "PP-2021-29"
    # the first number is unreadable: the next one is an earlier amendment, not the amended rule
    assert named_rule("Undang-Undang Nomor T Tahun 1983 sebagaimana telah diubah dengan Undang-Undang Nomor 36 Tahun 2008") is None
    assert earlier_amendments("Peraturan Kepala Badan Pengawas Obat dan Makanan Nomor 24 Tahun 2017 tentang Obat (Berita Negara Tahun 2017 Nomor 1692) "
                              "sebagaimana telah beberapa kali diubah dengan Peraturan Badan Pengawas Obat dan Makanan: a. Nomor 15 Tahun 2O19 "
                              "tentang Perubahan atas Peraturan Kepala Badan Pengawas Obat dan Makanan Nomor 24 Tahun 2017 (Berita Negara Tahun "
                              "2019 Nomor 779); dan b. Nomor 27 Tahun 2020 tentang Perubahan Kedua") == ["PERBPOM-2019-15", "PERBPOM-2020-27"]
    assert earlier_amendments("Peraturan Otoritas Jasa Keuangan Nomor 71/POJK.05/2016 sebagaimana telah diubah dengan Peraturan Otoritas Jasa "
                              "Keuangan Nomor 27/POJK.05/2018 tentang Perubahan atas Nomor 71/POJK.05/2016") == ["POJK-2018-27"]
    assert earlier_amendments("Peraturan Menteri Keuangan Nomor 96 Tahun 2023 tentang Barang Kiriman") == []

    def ops(text, rule="Beberapa ketentuan dalam Peraturan Pemerintah Nomor 36 Tahun 2021 tentang Pengupahan diubah sebagai berikut:"):
        return [(o["op"], o["pasal"], {a["no"]: a["text"] for a in o["articles"]})
                for o in parse_amendment(f"\nPasal I\n{rule}\n{text}\nPasal II\nPeraturan ini mulai berlaku.")["ops"]]
    # one instruction on two lines (PP 51/2023); a full stop is all that ends a deletion
    assert ops("1. Ketentuan ayat (1) Pasal 25 diubah dan\nketentuan Pasal 25 ayat (4) dihapus, sehingga\nPasal 25 berbunyi sebagai berikut:\nPasal 25\n"
               "Upah minimum.\n2. Pasal16dihapus.") == [("modify", ["25"], {"25": "Upah minimum."}), ("delete", ["16"], {})]
    # split and misread numbers, a misread "yakni": the heading below the instruction decides
    assert ops("4. Ketentuan Pasal 1 1 diubah sehingga berbunyi sebagai berikut:\nPasal 1 1\nA.\n2t. Ketentuan huruf a Pasa1 208 diubah, sehingga Pasal 20B\n"
               "berbunyi sebagai berikut:\nPasal 208\nB.\n6. Di antara Pasal 91 dan Pasal 92 disisipkan 2 (dua) pasal, yalni Pasal 91A dan\nPasal 918 sehingga berbunyi "
               "sebagai berikut:\nPasal 91A\nC.\nPasal 918\nD.") == [("modify", ["11"], {"11": "A."}), ("modify", ["208"], {"208": "B."}), ("insert", ["91A", "91B"], {"91A": "C.", "91B": "D."})]
    # new text without a readable heading is not taken for the article (it is reported as not applied)
    assert ops("1. Ketentuan Pasal 35 diubah sehingga berbunyi sebagai berikut:\nPaHIl135\n(1) Bcrda sarkan hasil.") == [("modify", ["35"], {})]
    # the foot of a page announces 86 before 85 is done; nothing is lost between the two
    assert [o[1] for o in ops("84. Pasal 51 dihapus.\n86. Pasal 53 . . .\n85. Pasal 52 dihapus.\nREPUBLIK INDONESIA\n86. Pasal 53 dihapus.")] == [["51"], ["52"], ["53"]]
    # an article in the title of the amended rule is not the one that changes
    assert ops("1. Ketentuan huruf A dalam tabel Lampiran Peraturan Menteri Keuangan Nomor 10 Tahun 2025 tentang Pajak Penghasilan Pasal 21\ndiubah sehingga berbunyi "
               "sebagai berikut:\nA. Kode")[0][:2] == ("annex", [])
    assert ops("5. Pasal 8 dihapus.\n6. Mengubah Lampiran menjadi sebagaimana tercantum dalam Lampiran\nyang merupakan bagian tidak terpisahkan dari Peraturan Menteri ini.")[1][:2] == ("annex", [])
    assert ops("sehingga berbunyi sebagai berikut:\nPasal 18A\nBaru.", "Ketentuan Pasal 18A dalam Peraturan Pemerintah Nomor 36 Tahun 2023 diubah") == [("modify", ["18A"], {"18A": "Baru."})]
    assert ops("1. Pasal 5 dihapus.\nPasal II\nBerlaku.\n2. Pasal 6 dihapus.") == []  # pages out of order
    assert lettered("3L", ["3M", "3N", "30", "3P"]) == ["3M", "3N", "3O", "3P"] and lettered("112", ["1121"]) == ["112A"]
    assert lettered("68", ["68A", "68B", "68E"], ["68A", "68B", "68C", "68D", "68E"]) == ["68A", "68B", "68C", "68D", "68E"]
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
    assert clean_refs("Ketentuan ayat (1) Pasal 1O diubah") == "Ketentuan ayat (1) Pasal 10 diubah"
    lost = "Beberapa ketentuan dalam Peraturan Pemerintah Nomor 42 Tahun 2024 diubah sebagai berikut:\nKetentuan Pasal 160 diubah sehingga " \
           "berbunyi sebagai berikut:\nPasal 160\n(4) Dihapus.\nKetentuan Pasal 161 diubah sehingga berbunyi sebagai\nberikut:\nPasal 161\n(1) x"
    assert [(o["op"], o["pasal"]) for o in parse_amendment(lost)["ops"]] == [("modify", ["160"]), ("modify", ["161"])]
    print("articles ok")
