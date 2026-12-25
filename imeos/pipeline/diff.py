"""Diff engine.

Three kinds of change a client cares about:
  1. amendment   -- "Perubahan atas X": apply Pasal I operations to the prior
                    consolidated text of X, report old vs new per article.
  2. replacement -- a new regulation revokes X and restates the topic: align
                    articles by content similarity and diff them.
  3. annex       -- tariff/threshold tables in the Lampiran: extract money,
                    percentage and unit figures and pair them in order.
Every output carries `confidence` so the UI can ask for human review instead
of presenting a guess as fact.
"""
import difflib
import re

from articles import split_articles, parse_amendment

MONTHS = {"januari": 1, "februari": 2, "maret": 3, "april": 4, "mei": 5, "juni": 6, "juli": 7,
          "agustus": 8, "september": 9, "oktober": 10, "november": 11, "desember": 12}


def tokens(t):
    return re.findall(r"\w+[\w.,/-]*\w|\w|[^\w\s]", t or "")


def _squash(t):
    """Undo PDF extraction noise so the diff shows legal changes, not layout: "masing - masing", "ayat ( 1)"."""
    t = re.sub(r"(\w)\s+-\s*(\w)|(\w)\s*-\s+(\w)", lambda m: (m.group(1) or m.group(3)) + "-" + (m.group(2) or m.group(4)), t or "")
    t = re.sub(r"\(\s+", "(", t)
    return re.sub(r"\s+\)", ")", t)


def _heal_split_words(text, vocab):
    """Re-join "Pasa r" -> "Pasar" when the joined form exists in the other version."""
    toks = (text or "").split(" ")
    out, i = [], 0
    while i < len(toks):
        if i + 1 < len(toks) and (toks[i] + toks[i + 1]).strip(".,;:") in vocab and toks[i].strip(".,;:") not in vocab:
            out.append(toks[i] + toks[i + 1])
            i += 2
        else:
            out.append(toks[i])
            i += 1
    return " ".join(out)


def word_diff(old, new):
    """[[op, text]] with op in = - +, merged into runs for compact JSON."""
    old, new = _squash(old), _squash(new)
    va = {w.strip(".,;:") for w in old.split()}
    vb = {w.strip(".,;:") for w in new.split()}
    new, old = _heal_split_words(new, va), _heal_split_words(old, vb)
    a, b = tokens(old), tokens(new)
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            out.append(["=", " ".join(a[i1:i2])])
        else:
            if i2 > i1:
                out.append(["-", " ".join(a[i1:i2])])
            if j2 > j1:
                out.append(["+", " ".join(b[j1:j2])])
    return out


def similarity(a, b):
    return difflib.SequenceMatcher(None, tokens(a), tokens(b), autojunk=False).ratio()


def _pkey(no):
    m = re.match(r"(\d+)([A-Z]*)", no)
    return (int(m[1]), len(m[2]), m[2]) if m else (9999, 0, no)  # 3Z before 3AA


# "Bagian Kedua ..." and "Paragraf 1 ..." head the article after them; the text has them at the end of the one before.
HEADING = re.compile(r"(?:(?<=[.;:)])\s+|\n\s*)(?:Bagian\s+(?:Ke\w+|Pertama)|Paragraf\s+\d+)\s+[A-Z][^.;:]{3,400}$")


def body(text):
    m = HEADING.search(text)
    return text[:m.start()] if m else text


# ------------------------------------------------------------------ amendment

def apply_amendment(base_articles, amend):
    """Return (new_articles, changes)."""
    arts = {a["no"]: dict(a) for a in base_articles}
    changes = []
    for op in amend["ops"]:
        if op["op"] in ("modify", "insert"):
            for new in op["articles"] or []:
                # "Di antara ayat (1) dan ayat (2) Pasal 7 disisipkan ..." changes an article that is there
                old = arts.get(new["no"])
                was = old["text"] if old else ""
                if body(new["text"]) == new["text"]:
                    was = body(was)
                changes.append({"kind": "modified" if old else "added", "pasal": new["no"],
                                "instruction": op["instruction"], "old": was, "new": new["text"],
                                "diff": word_diff(was, new["text"]) if old else [["+", new["text"]]]})
                if old:
                    changes[-1]["similarity"] = round(similarity(was, new["text"]), 3)
                arts[new["no"]] = {"no": new["no"], "chapter": (old or {}).get("chapter"),
                                   "text": new["text"] + (old["text"][len(was):] if old else "")}
            if lost := [n for n in op["pasal"] if all(n != a["no"] for a in op["articles"])]:
                changes.append({"kind": "unparsed", "pasal": ", ".join(lost), "instruction": op["instruction"]})
        elif op["op"] == "delete":
            for no in op["pasal"]:
                old = arts.pop(no, None)
                was = body(old["text"]) if old else ""
                changes.append({"kind": "deleted", "pasal": no, "instruction": op["instruction"], "old": was, "new": "",
                                "diff": [["-", was]] if old else []})
        else:
            changes.append({"kind": op["op"], "pasal": ", ".join(op["pasal"]) or "-", "instruction": op["instruction"]})
    return sorted(arts.values(), key=lambda a: _pkey(a["no"])), changes


def not_applied(changes):
    """Articles an amendment changes that the merged text still shows as they were."""
    return sorted({n for c in changes if c["kind"] == "unparsed" for n in c["pasal"].split(", ")}, key=_pkey)


# ---------------------------------------------------------------- replacement

def diff_replacement(old_articles, new_articles, threshold=0.45):
    old_articles, new_articles = ([{**a, "text": body(a["text"])} for a in x] for x in (old_articles, new_articles))
    changes, used = [], set()
    for new in new_articles:
        best, score = None, 0
        for old in old_articles:
            if old["no"] in used:
                continue
            s = similarity(old["text"][:1500], new["text"][:1500])
            if s > score:
                best, score = old, s
        if best is not None and score >= threshold:
            used.add(best["no"])
            if score < 0.999:
                changes.append({"kind": "modified", "pasal": new["no"], "old_pasal": best["no"],
                                "old": best["text"], "new": new["text"], "similarity": round(score, 3),
                                "diff": word_diff(best["text"], new["text"])})
        else:
            changes.append({"kind": "added", "pasal": new["no"], "old": "", "new": new["text"],
                            "diff": [["+", new["text"]]]})
    for old in old_articles:
        if old["no"] not in used:
            changes.append({"kind": "deleted", "pasal": old["no"], "old": old["text"], "new": "",
                            "diff": [["-", old["text"]]]})
    return changes


# ---------------------------------------------------------------------- annex

FIG = re.compile(r"Rp\.?\s*([\d.]+)(?:,(\d+))?\s*(?:Per\s*\n?\s*(gram|mililiter|cartridge|batang|kilogram|liter|unit|kemasan))?"
                 r"|(\d+(?:,\d+)?)\s*%", re.I)


def annex_sections(text):
    i = text.find("\nLAMPIRAN")
    lamp = text[i:] if i >= 0 else ""
    parts = re.split(r"\n(?=(?:[A-H8]\.\s+)?[A-Z][A-Z ,/]{12,}TAHUN\s+\d{4}\s*\n)", lamp)
    out = []
    for p in parts:
        title = p.strip().split("\n")[0]
        year = re.search(r"TAHUN\s+(\d{4})", title)
        figs = []
        for m in FIG.finditer(p):
            if m.group(1):
                figs.append({"value": float(m.group(1).replace(".", "") + "." + (m.group(2) or "0")),
                             "unit": (m.group(3) or "").lower(), "kind": "idr",
                             "context": re.sub(r"\s+", " ", p[max(0, m.start() - 110):m.start()]).strip()[-100:]})
            else:
                figs.append({"value": float(m.group(4).replace(",", ".")), "unit": "%", "kind": "pct",
                             "context": re.sub(r"\s+", " ", p[max(0, m.start() - 110):m.start()]).strip()[-100:]})
        if figs:
            out.append({"title": title[:160], "year": int(year.group(1)) if year else None, "figures": figs})
    return out


def _row_label(ctx):
    """Last list item ("a. Rokok Elektrik Padat") preceding a figure; the figure itself is stripped."""
    ctx = re.sub(r"Rp\.?\s*[\d.,]+\s*(?:Per\s*\w+)?", " ", ctx)
    parts = re.split(r"(?=(?:^|\s)[a-z0-9]\.\s+[A-Z])", ctx)
    return re.sub(r"\s+", " ", parts[-1] if parts else ctx).strip()


def diff_annex(old_text, new_text, row_labels=None):
    """Compare the last table in force in the old text with the first table of the new text."""
    old_s, new_s = annex_sections(old_text), annex_sections(new_text)
    if not old_s or not new_s:
        return None
    o, n = old_s[-1], new_s[0]
    of, nf = o["figures"], n["figures"]
    same_shape = len(of) == len(nf) and all(
        not x["unit"] or not y["unit"] or x["unit"] == y["unit"] for x, y in zip(of, nf))
    rows = []
    for k in range(len(of) if same_shape else 0):  # otherwise the k-th figure of one table is another item in the other
        a, b = of[k]["value"], nf[k]["value"]
        rows.append({"idx": k, "label": (row_labels or {}).get(k, _row_label(nf[k]["context"])), "unit": nf[k]["unit"] or of[k]["unit"],
                     "old": a, "new": b, "change_pct": round((b - a) / a * 100, 2) if a else None})
    return {"old_table": o["title"], "new_table": n["title"], "rows": rows,
            "confidence": "high" if same_shape else "low",
            "note": "" if same_shape else "新旧附件的数字对不齐，没有逐行对比，请看原文。"}


# --------------------------------------------------------------- dates / meta

def effective_dates(text):
    out = []
    for m in re.finditer(r"mulai\s+berlaku\s+(?:sejak|pada)\s+tanggal\s+(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", text, re.I):
        mon = MONTHS.get(m.group(2).lower())
        if mon:
            ctx = re.sub(r"\s+", " ", text[max(0, m.start() - 220):m.start()])
            out.append({"date": f"{m.group(3)}-{mon:02d}-{int(m.group(1)):02d}", "context": ctx[-220:]})
    if re.search(r"mulai\s+berlaku\s+pada\s+tanggal\s+diundangkan", text, re.I):
        out.append({"date": "on_promulgation", "context": "Peraturan ini mulai berlaku pada tanggal diundangkan."})
    return out


UNITS = {"satu": 1, "dua": 2, "tiga": 3, "empat": 4, "lima": 5, "enam": 6, "tujuh": 7, "delapan": 8, "sembilan": 9,
         "sepuluh": 10, "sebelas": 11, "seratus": 100}


def number_words(w):
    """"dua belas" -> 12, "empat puluh lima" -> 45, "seratus delapan puluh" -> 180; None when unreadable."""
    n = 0
    for t in re.sub(r"\s+", " ", w.lower()).strip().split(" "):
        if t in UNITS:
            n += UNITS[t]
        elif t == "belas" and 0 < n < 10:
            n += 10
        elif t == "puluh" and 0 < n % 100 < 10:
            n = n - n % 100 + n % 100 * 10
        else:
            return None
    return n or None


def _day(d, month, y):
    mon = MONTHS.get(month.lower())
    return f"{y}-{mon:02d}-{int(d):02d}" if mon and 1 <= int(d) <= 31 else None


def promulgated_on(text):
    """"Diundangkan di Jakarta pada tanggal 23 Juli 2025" from the signature block, or None when it was not readable."""
    m = re.search(r"Diundangkan\s+di\s+[A-Za-z]+\s+pada\s+tanggal\s+(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})\b", text, re.I)
    return _day(*m.groups()) if m else None


def enacted_on(text):
    """The signing date, from the block right above "Diundangkan di ..." (an annex may hold forms with a block of their own)."""
    m = re.search(r"(?:Ditetapkan|Disahkan)\s+di\s+[A-Za-z]+\s+pada\s+tanggal\s+(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})\b"
                  r"(?=.{0,400}?Diundangkan\s+di\b)", text, re.I | re.S)
    return _day(*m.groups()) if m else None


def stamp_day(stamp):
    """ISO date of a stamp "18 Mei 2026"; None for "" and for a month that is no month."""
    return _day(*stamp.split(" ")) if stamp and stamp.count(" ") == 2 else None


def dictums(text):
    """A Keputusan has dictums (KESATU, KEDUA, ...) in place of articles: all between MEMUTUSKAN and the signature."""
    m = re.search(r"\bMEMUTUSKAN\b(.+?)\bDitetapkan\s+di\b", text, re.S)
    return [{"no": "", "text": m.group(1)}] if m else []


def own_start(articles, decree=False):
    """When the whole rule starts, as its last "... ini mulai berlaku ..." clause says: ("date", "2027-01-01"),
    ("after", 6, "bulan") counted from promulgation, ("after enacted", 6, "bulan"), ("promulgated",), ("enacted",),
    or None when it is not clear.

    The last clause, because an amendment first restates articles of the amended rule, start date included
    ("Peraturan Menteri ini mulai berlaku sejak tanggal 20 Mei 2026"), and gives its own in Pasal II. `decree`
    says the rule is a Keputusan or the like: in a Peraturan such a clause comes from a form in its annex."""
    text = re.sub(r"\s+", " ", " ".join(a["text"] for a in articles[-2:]))
    split = r"\b" + r"\s?".join("mulai") + r"\s+" + r"\s?".join("berlaku") + r"\b"  # "m ulai berlaku" in scans
    text = re.sub(split, "mulai berlaku", text, flags=re.I)
    for word in ("tanggal", "diundangkan", "ditetapkan", "terhitung"):  # "pada tangga l diundangkan"
        text = re.sub(r"\b" + r"\s?".join(word) + r"\b", word, text)
    if re.search(r"\bberlaku\s+surut\b|\blaku\s+surut\b", text, re.I):
        return None  # retroactive: sources differ on which date to show
    kind = r"(?:Keputusan|Instruksi|Surat\s+Edaran)" if decree else r"(?:Undang-Undang|Peraturan)"
    for m in reversed(list(re.finditer(r"\bmulai\s+berlaku\s+(?=(?P<rest>[^.;]{3,200}))", text, re.I))):
        lead = re.split(r"[.;:]\s|\bPasal\s+[IVX]+\s", text[:m.start()])[-1].strip()
        lead = re.sub(r"^(?:(?:\d+\.|\(\d+\)|[a-z]\.)\s+)+", "", lead)
        if re.search(r"\b(?:Pasal|ayat|huruf|ketentuan|kecuali|dikecualikan|Lampiran|saat|sejak|sebelum|sebelumnya)\b", lead, re.I):
            continue  # part of the rule, or "Pada saat Peraturan Menteri ini mulai berlaku, ..."
        if not decree and re.match(r"(?:Kedua\s+|Ketiga\s+)?(?:Keputusan|Instruksi|Surat)\b", lead, re.I):
            continue  # a form in the annex
        if not re.search(kind + r"\b[^.;:]{0,90}\s(?:ini|in\s?i|inl|lni|m1)$", lead, re.I):
            return None
        rest = m.group("rest")
        d = re.match(r"(?:terhitung\s+)?(?:(?:pada|sejak|mulai)\s+)?tanggal\s+(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})\b", rest, re.I)
        if d:
            day = _day(*d.groups())
            return ("date", day) if day else None
        d = re.match(r"(?:efektif\s+)?(?:setelah\s+)?(\d{1,3})\s*\(([a-z ]+)\)\s*(hari|bulan|tahun)(\s+kerja)?(?:\s+kalender)?\s*"
                     r"(?:terhitung\s+)?(?:sejak|setelah)\s+(?:tanggal\s+)?(?:diundangkan|pengundangan|(ditetapkan|penetapan))", rest, re.I)
        # digits and words must agree, which catches most misread scans; working days need a holiday calendar
        if d and not d.group(4) and number_words(d.group(2)) == int(d.group(1)):
            return ("after enacted" if d.group(5) else "after", int(d.group(1)), d.group(3).lower())
        if re.match(r"(?:terhitung\s+)?(?:pada|sejak|mulai)\s+(?:tanggal|saat)\s+(?:diundangkan|pengundangan)", rest, re.I):
            return ("promulgated",)
        if re.match(r"(?:terhitung\s+)?(?:pada|sejak|mulai)\s+tanggal\s+ditetapkan", rest, re.I):
            return ("enacted",)
        return None
    return None


def diff_amendment_texts(prior_consolidated_articles, prior_text, amend_text):
    amend = parse_amendment(amend_text)
    if not amend:
        return None
    new_articles, changes = apply_amendment(prior_consolidated_articles, amend)
    annex = diff_annex(prior_text, amend_text)
    return {"type": "amendment", "target_text": amend["target_text"], "changes": changes, "annex": annex,
            "effective": effective_dates(amend_text), "consolidated": new_articles,
            "confidence": "medium" if not_applied(changes) else "high"}


if __name__ == "__main__":
    art = lambda *t: [{"no": str(i + 1), "chapter": None, "text": x} for i, x in enumerate(t)]
    assert number_words("dua belas") == 12 and number_words("empat puluh lima") == 45
    assert number_words("seratus delapan puluh") == 180 and number_words("en am") is None
    assert own_start(art("x", "Peraturan Menteri ini mulai berlaku setelah 6 (enam) bulan terhitung sejak tanggal diundangkan.")) == ("after", 6, "bulan")
    assert own_start(art("x", "Peraturan Menteri ini mulai berlaku pada tanggal 1 Januari 2027.")) == ("date", "2027-01-01")
    assert own_start(art("x", "Peraturan Menteri ini m ulai berlaku setelah 3 (tiga) bulan terhitung sejak tanggal diundangkan.")) == ("after", 3, "bulan")
    assert own_start(art("x", "Peraturan Menteri ini mulai berlaku pada tangga l diundangkan.")) == ("promulgated",)
    assert own_start(art("x", "Peraturan Menteri ini mulai berlaku pada saat diundangkan.")) == ("promulgated",)
    block = "Ditetapkan di Jakarta\npada tanggal 11 Mei 2026\nMENTERI,\nDiundangkan di Jakarta\npada tanggal \u0414\nDIREKTUR"
    assert enacted_on(block) == "2026-05-11" and promulgated_on(block) is None and enacted_on("Ditetapkan di Jakarta pada tanggal 11 Mei 2026") is None
    assert stamp_day("18 Mei 2026") == "2026-05-18" and stamp_day("") is None and stamp_day("18 Mai 2026") is None
    # an amendment restating the amended rule's start date, then its own in Pasal II, with and without a full stop
    assert own_start(art("Peraturan Menteri ini mulai berlaku sejak tanggal 20 Mei 2026. Pasal II Peraturan Menteri ini mulai berlaku pada tanggal diundangkan.")) == ("promulgated",)
    assert own_start(art("Peraturan Menteri ini mulai berlaku pada tanggal 20 Mei 2026 Pasal II Peraturan Menteri ini mulai berlaku pada tanggal diundangkan.")) == ("promulgated",)
    assert own_start(art("Peraturan Menteri ini mulai berlaku pada tanggal diundangkan, kecuali Pasal 5 mulai berlaku pada tanggal 1 Januari 2027.")) == ("promulgated",)
    assert own_start(art("Pada saat Peraturan Menteri ini mulai berlaku, PMK 1/2020 dicabut. Peraturan Menteri ini mulai berlaku sejak tanggal 1 Januari 2025.")) == ("date", "2025-01-01")
    # digits and words disagree (misread scan); a form in the annex; a retroactive start
    assert own_start(art("Peraturan Menteri ini mulai berlaku setelah 60 (enam) hari terhitung sejak tanggal diundangkan.")) is None
    assert own_start(art("Keputusan Menteri Keuangan ini mulai berlaku pada tanggal ditetapkan.")) is None
    assert own_start(art("Peraturan Badan ini mulai berlaku pada tanggal diundangkan dan berlaku surut sejak 1 Januari 2026.")) is None
    decree = "MEMUTUSKAN:\nKESATU : Menetapkan SOP.\nKEDUA : Keputusan ini mulai berlaku {}.\nDitetapkan di Jakarta\nLAMPIRAN\nKeputusan ini mulai berlaku pada tanggal 1 Mei 2020."
    said = lambda s: own_start(dictums(decree.format(s)), True)
    assert said("tanggal 18 Oktober 2026") == ("date", "2026-10-18") and said("pada tanggal ditetapkan") == ("enacted",)
    assert said("efektif 3 (tiga) bulan setelah tanggal ditetapkan") == ("after enacted", 3, "bulan")
    assert said("setelah 3 (tiga) hari kerja terhitung sejak tanggal ditetapkan") is None  # needs a holiday calendar
    amend = {"ops": [{"op": "insert", "pasal": ["7"], "instruction": "x", "articles": [{"no": "7", "text": "(1) a (1a) b"}]},
                     {"op": "insert", "pasal": ["7A"], "instruction": "x", "articles": [{"no": "7A", "text": "c"}]}]}
    assert [c["kind"] for c in apply_amendment([{"no": "7", "text": "(1) a"}], amend)[1]] == ["modified", "added"]
    # the heading of the next section is no part of the article, but stays in the merged text
    amend = {"ops": [{"op": "modify", "pasal": ["2"], "instruction": "x", "articles": [{"no": "2", "text": "(1) b."}]}]}
    merged, ch = apply_amendment(art("x", "(1) a. Bagian Kedua Izin Usaha Paragraf 1 Umum"), amend)
    assert ch[0]["old"] == "(1) a." and merged[1]["text"] == "(1) b. Bagian Kedua Izin Usaha Paragraf 1 Umum"
    # figures of two annexes are compared only where the tables have the same shape
    annex = lambda *f: "\nLAMPIRAN\n" + "\n".join(f)
    same, other = diff_annex(annex("A 5%", "B Rp1.000,00"), annex("A 6%", "B Rp1.000,00")), diff_annex(annex("A 5%", "B 7%"), annex("B 7%"))
    assert [(r["old"], r["new"]) for r in same["rows"]] == [(5, 6), (1000, 1000)] and same["confidence"] == "high"
    assert other["rows"] == [] and other["confidence"] == "low"
    # an article whose new text could not be read keeps the old one, and is named
    op = lambda kind, no, *texts: {"op": kind, "pasal": [no], "articles": [{"no": no, "text": x} for x in texts], "instruction": f"Pasal {no}"}
    merged, ch = apply_amendment(art("a", "b", "c"), {"ops": [op("modify", "1", "A"), op("modify", "2"), op("delete", "3"), op("insert", "1AA", "d"), op("insert", "1Z", "e")]})
    assert [(a["no"], a["text"]) for a in merged] == [("1", "A"), ("1Z", "e"), ("1AA", "d"), ("2", "b")] and not_applied(ch) == ["2"]
    assert body("a. sesuai dengan Bagian Kedua Undang-Undang ini.") == "a. sesuai dengan Bagian Kedua Undang-Undang ini."
    assert promulgated_on("Diundangkan di Jakarta\npada tanggal 23 Juli 2025") == "2025-07-23"
    print("diff ok")
