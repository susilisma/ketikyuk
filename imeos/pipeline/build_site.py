"""Turn crawl state into the static JSON the website reads.

    python build_site.py                 # full rebuild from state/
    python build_site.py --max-text 40   # download/parse at most 40 new PDFs this run

Outputs (imeos/data/regintel/):
  index.json            compact list of every regulation
  meta.json             counts, sources, generated_at
  alerts.json           recent, relevant changes with diff headlines
  docs/<ID>.json        parsed articles (+ consolidated text when amended)
  diffs/<ID>.json       old-vs-new for amending regulations
"""
import argparse
import calendar
import datetime as dt
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

import articles as A
import classify as C
import diff as D
import figures as F
import parse_pdf as P
from normalize import citations, extract_citations, mend
from sources import AGENCIES, BPK_JENIS, MINISTRY_SOURCES

HERE = Path(__file__).parent
STATE = HERE / "state"
OUT = HERE.parent / "data" / "regintel"
CURATED = HERE / "curated"
TODAY = dt.date.today().isoformat()

ISSUER_AGENCY = [
    (r"otoritas jasa keuangan", "ojk"), (r"bank indonesia", "bi"),
    (r"direktorat jenderal pajak", "djp"), (r"bea dan cukai", "djbc"), (r"jaminan produk halal", "bpjph"),
    (r"keuangan", "kemenkeu"), (r"perdagangan", "kemendag"), (r"perindustrian", "kemenperin"),
    (r"investasi|penanaman modal", "bkpm"), (r"ketenagakerjaan|tenaga kerja", "kemnaker"),
    (r"kesehatan", "kemenkes"), (r"pengawas obat", "bpom"), (r"hukum", "kemenkumham"),
    (r"komunikasi|digital|informatika", "komdigi"), (r"bank indonesia", "bi"),
    (r"otoritas jasa keuangan", "ojk"), (r"standardisasi", "bsn"), (r"pertanian", "kementan"),
    (r"energi dan sumber daya mineral", "esdm"), (r"kelautan dan perikanan", "kkp"), (r"perhubungan", "kemenhub"),
    (r"agraria|pertanahan nasional", "atrbpn"), (r"lingkungan hidup", "klh"), (r"kehutanan", "kemenhut"),
    (r"usaha mikro|usaha kecil", "umkm"), (r"koordinator bidang perekonomian", "kemenko"), (r"imigrasi", "imigrasi"),
    (r"pemerintah pusat|presiden|dewan perwakilan|sekretariat negara", "presiden"),
]


def agency_of(issuer, form):
    if form in ("UU", "PERPPU", "PP", "PERPRES", "KEPPRES", "INPRES"):
        return "presiden" if form != "UU" else "dpr_presiden"
    for rx, key in ISSUER_AGENCY:
        if re.search(rx, issuer or "", re.I):
            return key
    return "various"


def load_records():
    recs, page = {}, {}
    for f in (STATE / "bpk").glob("*.json"):
        r = json.loads(f.read_text("utf8"))
        if not r.get("year"):
            continue
        page[r["bpk_id"]] = r["id"]
        prev = recs.get(r["id"])
        if prev is None or r["fetched_at"] > prev["fetched_at"]:
            recs[r["id"]] = r
    # Regulations a ministry portal lists but BPK does not have yet (crawl_portals.py)
    for f in (STATE / "portal").glob("*.json") if (STATE / "portal").exists() else []:
        r = json.loads(f.read_text("utf8"))
        if r["id"] not in recs:
            recs[r["id"]] = r
    # BPK links each relation to a page, and that number is exact; its label often has a short name the citation
    # reader does not know ("Permenkum No. 14 Tahun 2026", "Permen ATR/Kepala BPN No. 3 Tahun 2025")
    for r in recs.values():
        for x in r.get("relations", []):
            x["target"] = page.get(x.get("target_bpk_id")) or x.get("target")
        r["relations"] = [x for x in r.get("relations", []) if not backwards(r, x, recs)]
    return recs


def backwards(r, x, recs):
    """A link that has a rule amended or revoked by one of an earlier year: BPK lists a few both ways round."""
    m = re.search(r"-(\d{4})-", x.get("target") or "")
    return bool(m) and (int(m[1]) < r["year"] if x["type"].endswith("dengan") else int(m[1]) > r["year"])


def first_date(r):
    """Publication date for alerts; portal records may only have the day we first saw them."""
    return r.get("date_promulgated") or r.get("date_enacted") or r.get("date_listed") or r.get("first_seen") or ""


def sort_date(r):
    """Library order. An undated portal entry from an earlier year goes with its year, not with today."""
    d = r.get("date_enacted") or r.get("date_promulgated") or r.get("date_listed")
    if d:
        return d
    seen = r.get("first_seen") or ""
    return seen if seen[:4] == str(r["year"]) else f"{r['year']}-01-01"


def apply_curated_records(recs):
    """Person-checked against the signed text or the issuer's own JDIH page.
    curated/records.json: regulations no crawler has (a source's own record wins once it appears);
    curated/overrides.json: fields a source states wrongly, e.g. BPK's Tanggal Berlaku set to the signing date;
    curated/by_image.json: scans whose text layer reads worse than their page images."""
    path = CURATED / "records.json"
    for c in json.loads(path.read_text("utf8")) if path.exists() else []:
        if c["id"] not in recs:
            recs[c["id"]] = {k: v for k, v in c.items() if k != "why"}
    path = CURATED / "overrides.json"
    for c in json.loads(path.read_text("utf8")) if path.exists() else []:
        if c["id"] in recs:
            recs[c["id"]].update(c["set"], checked=list(c["set"]))
    path = CURATED / "by_image.json"
    for i in json.loads(path.read_text("utf8")) if path.exists() else []:
        if i in recs:
            recs[i]["by_image"] = True


OTHER_SIDE = {"Mengubah": "Diubah dengan", "Mengubah sebagian": "Diubah sebagian dengan",
              "Mencabut": "Dicabut dengan", "Mencabut sebagian": "Dicabut sebagian dengan"}


def link(recs, source, kind, target, by):
    """State a link on both rules, in place of what a source says about the two."""
    for a, b, type_ in ((source, target, kind), (target, source, OTHER_SIDE[kind])):
        r = recs[b]
        num = r["number_raw"]  # "26/PMK.010/2022" already carries its year
        label = f"{r['form']} {num}" if num.endswith(f"/{r['year']}") else f"{r['form']} {num}/{r['year']}"
        recs[a]["relations"] = [x for x in recs[a]["relations"] if x.get("target") != b] + [
            {"type": type_, "target": b, "source": by, "label": label}]


def apply_curated_relations(recs):
    """Relations a person read in the text that a source leaves out or states wrongly, e.g. a PP revoking an agency
    regulation it does not number; the type "none" takes a wrong link away. See curated/relations.json."""
    path = CURATED / "relations.json"
    for c in json.loads(path.read_text("utf8")) if path.exists() else []:
        a, b = c["source"], c["target"]
        if a not in recs or b not in recs:
            continue
        if c["type"] == "none":
            for x, y in ((a, b), (b, a)):
                recs[x]["relations"] = [r for r in recs[x]["relations"] if r.get("target") != y]
        else:
            link(recs, a, c["type"], b, "curated")


def unrevoke(recs, i):
    """BPK's "Tidak Berlaku" no longer holds once the revocation it rests on turned out to be an amendment or partial."""
    r = recs[i]
    if r.get("status_bpk") == "Tidak Berlaku" and "status_bpk" not in r.get("checked", ()) and not any(
            x["type"] == "Dicabut dengan" for x in r["relations"]) and not any(
            x["type"] == "Mencabut" and x.get("target") == i for o in recs.values() for x in o["relations"]):
        r["status_bpk"] = "Berlaku"


def settle_partials(recs):
    """Where the newer rule's page says "Mencabut sebagian", BPK's page of the older one lists it twice, as partly and as
    wholly revoked, and gives the status "Tidak Berlaku" (Permenaker 8/2020 lost three provisions to Permenaker 11/2026)."""
    for i, r in recs.items():
        for j in {x["target"] for x in r["relations"] if x["type"] == "Dicabut sebagian dengan" and x.get("target") in recs}:
            says = {x["type"] for x in recs[j]["relations"] if x.get("target") == i}
            whole = [x for x in r["relations"] if x["type"] == "Dicabut dengan" and x.get("target") == j]
            if whole and "Mencabut sebagian" in says and "Mencabut" not in says:
                r["relations"] = [x for x in r["relations"] if x not in whole]
                unrevoke(recs, i)


def titled_base(rec, recs):
    """The rule that a title "Perubahan Kedua atas <rule>" names, when we hold it."""
    m = re.search(r"\bPerubahan\s+(?:(?:Ke\w+|Pertama)\s+(?:Belas\s+)?)?atas\s+", rec.get("title") or "", re.I)
    # after another rule's number the amendment is that rule's: "Pencabutan Permenperin 15/2016 ... Perubahan atas ..."
    if not m or any(i.split("-", 1)[1] != rec["id"].split("-", 1)[1] for i, _ in citations(rec["title"][:m.start()])):
        return None
    cites = citations(rec["title"][m.end():])
    if not cites or cites[0][1] > 12:  # "atas Lampiran Peraturan ..." still names it; a later one is part of its title
        return None
    form, year, num = cites[0][0].split("-")
    if form == "PBI":  # filed as PERATURANBI; "20/4/PBI/2018" is No. 4 of the 20th year, so the whole number decides
        raw = re.search(r"\d+/\d+/PBI/\d{4}", rec["title"][m.end():])
        return next((i for i, r in recs.items() if r["form"] == "PERATURANBI" and r["year"] == int(year) and
                     (r["number_raw"] == raw[0] if raw else r["number_raw"] == num)), None)
    return cites[0][0] if cites[0][0] in recs and cites[0][0] != rec["id"] else None


def settle_amendments(recs):
    """A rule titled "Perubahan atas X" amends X. BPK leaves some of these links out and files others as revocations,
    which had PMK 157/2023 revoked by its own first amendment. Returns {amending rule: rule amended}."""
    bases = {i: b for i, r in recs.items() if (b := titled_base(r, recs))}
    for i, b in bases.items():
        r, base = recs[i], recs[b]
        says = {x["type"] for x in r["relations"] if x.get("target") == b}
        said = {x["type"] for x in base["relations"] if x.get("target") == i}
        if "Mencabut" in says or "Dicabut dengan" in said:
            link(recs, i, "Mengubah", b, "title")
            unrevoke(recs, b)
        elif not any(t.startswith("Mengubah") for t in says) and not any(t.startswith("Diubah") for t in said):
            link(recs, i, "Mengubah", b, "title")
    return bases


def made(name):
    """(year, number) of a rule by its id or by BPK's label ("Permentan No. 34 Tahun 2023", "POJK 7/POJK.04/2015")."""
    m = re.search(r"-(?P<y>\d{4})-(?P<n>\d+)|(?P<n2>\d+)(?:/\S*?/|\D+?)(?P<y2>\d{4})\b", name)
    return (int(m["y"] or m["y2"]), int(m["n"] or m["n2"])) if m else (0, 0)


def amendments_of(r):
    """Every rule that amended r: its id, or BPK's label where we have no id for it."""
    return r["amended_by"] + [x["label"] for x in r["relations"] if x["type"].startswith("Diubah") and not x.get("target")]


def older(recs, name, rid):
    """Whether `name` (an id or a label) was made before the rule rid."""
    a, b = recs.get(name, {}).get("date_enacted"), recs[rid].get("date_enacted")
    return a < b if a and b else made(name) < made(rid)


def add_named_amendments(recs, texts):
    """An amendment names the ones before it. BPK leaves some out: for PMK 96/2023 it lists PMK 4/2025, whose text also
    names PMK 111/2023."""
    for rid, t in texts.items():
        base = recs.get(amendment_target(t, recs[rid])) if t.get("amendment") else None
        if not base:
            continue
        known = {made(x) for x in amendments_of(base)}
        for i in A.earlier_amendments(t["amendment"]["target_text"]):
            form, year, num = i.split("-")
            if i == base["id"] or made(i) in known or rank(form) != rank(base["form"]):
                continue  # another level: a law named inside the title of the amended rule
            if i in recs:
                link(recs, i, "Mengubah", base["id"], "text")
            else:
                base["relations"].append({"type": "Diubah dengan", "target": i, "label": f"{form} {num}/{year}", "source": "text"})


def fall_with_base(recs, bases):
    """An amendment ends with the rule it amended: "Permendag 16/2025 sebagaimana telah diubah dengan Permendag 37/2025
    dicabut" ends both, and BPK often marks only the first."""
    for i, b in bases.items():
        r, base = recs[i], recs[b]
        for v in base["revoked_by"]:
            if (v in recs and v != i and v not in r["revoked_by"]
                    and (recs[v].get("date_enacted") or "") > (r.get("date_enacted") or "9999")):
                link(recs, v, "Mencabut", i, "base")


def compute_status(recs):
    """Merge forward relations (from each record) with reverse edges (from others)."""
    inbound = defaultdict(list)
    for r in recs.values():
        for rel in r.get("relations", []):
            if rel.get("target"):
                inbound[rel["target"]].append((rel["type"], r["id"]))
    def started(i):
        return ((recs.get(i) or {}).get("date_effective") or "") <= TODAY

    for rid, r in recs.items():
        # links as this record states them, and as the other side states them; a target we do not hold is None
        own, back = [(x["type"], x.get("target")) for x in r["relations"]], inbound.get(rid, [])
        amended_by = sorted({i for t, i in own if i and t in ("Diubah dengan", "Diubah sebagian dengan")}
                            | {i for t, i in back if t in ("Mengubah", "Mengubah sebagian")})
        revokers = {i for t, i in own if t == "Dicabut dengan"} | {i for t, i in back if t == "Mencabut"}
        revoked_by = sorted(i for i in revokers if i)
        # it stays in force until the rule that revokes it starts, though BPK writes "Tidak Berlaku" at once
        still = bool(revokers) and not any(started(i) for i in revokers)
        # its own "Dicabut sebagian dengan" only: one pointing here says this rule partly revoked that one
        partial = any(started(i) for t, i in own if t == "Dicabut sebagian dengan") or any(
            started(i) for t, i in back if t == "Mencabut sebagian")
        if not still and (revokers or r.get("status_bpk") == "Tidak Berlaku"):
            status = "revoked"
        elif r.get("date_effective") and r["date_effective"] > TODAY:
            status = "not_yet_effective"
        elif partial:
            status = "partially_revoked"
        elif amended_by or any(t in ("Diubah dengan", "Diubah sebagian dengan") for t, _ in own):
            status = "amended"  # also by a rule that is not in the library
        else:
            status = "in_force" if still or r.get("status_bpk") == "Berlaku" else "unknown"
        r["status"], r["amended_by"], r["revoked_by"] = status, amended_by, revoked_by


def add_period(day, n, unit):
    d = dt.date.fromisoformat(day)
    if unit == "hari":
        return (d + dt.timedelta(days=n)).isoformat()
    months = d.month - 1 + n * (12 if unit == "tahun" else 1)
    y, m = d.year + months // 12, months % 12 + 1
    return dt.date(y, m, min(d.day, calendar.monthrange(y, m)[1])).isoformat()


DECREE_FORMS = ("KMK", "KEP", "KEPPRES", "INPRES", "SE")


def days_between(a, b):
    return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days


def from_scan(t):
    """Read by OCR because the PDF has no usable text layer. A text read from the page images by choice is the better one."""
    return bool(t.get("ocr_pages")) and not t.get("by_image")


def correct_signing(recs, texts):
    """Signing and promulgation date from the signature page: BPK's, typed by hand, are at times a month or a year off,
    or the one stands for the other, and a start "30 days after promulgation" is then wrong as well. The Ministry of
    Law's stamp or the printed date decides; a scan's digit may be misread, so it only fills a blank. A rule is numbered
    in the year it is signed, so a page that prints another year is itself wrong (Permentan 36/2016: "4 Agustus 2015")."""
    changed = []
    for rid, t in texts.items():
        r = recs[rid]
        checked = r.get("checked", ())
        annexed = ratifies_perppu(r)  # the text also holds the Perppu, signed on another day
        printed = {k: None if annexed or from_scan(t) and r.get(k) else read(t["text"])
                   for k, read in (("date_enacted", D.enacted_on), ("date_promulgated", D.promulgated_on))}
        new = printed["date_enacted"]
        if new and "date_enacted" not in checked and new != r.get("date_enacted") and int(new[:4]) == r["year"]:
            r["date_enacted_bpk"], r["date_enacted"] = r.get("date_enacted"), new
            changed.append(rid)
        new = D.stamp_day(t.get("stamped")) or printed["date_promulgated"]
        if not new or r.get("date_enacted") and not 0 <= days_between(r["date_enacted"], new) <= 120:
            continue
        if "date_promulgated" not in checked and new != r.get("date_promulgated"):
            r["date_promulgated_bpk"], r["date_promulgated"] = r.get("date_promulgated"), new
            changed.append(rid)
        r["promulgation_read"] = r["date_promulgated"] == new
    return changed


def stated_start(rec, t):
    """(start date the rule itself states, kind of clause), or (None, None) when it does not say, or when the
    promulgation date the sum needs is not sound."""
    decree = rec["form"].startswith(DECREE_FORMS)
    s = D.own_start(t["articles"], decree)
    if not s and (decree or not t["articles"]):  # an amendment that only replaces an annex has no numbered article
        s = D.own_start(D.dictums(t["text"]), decree)
    de, dp = rec.get("date_enacted"), rec.get("date_promulgated")
    if not s:
        return None, None
    if s[0] == "date":
        ok = not de or -2 <= int(s[1][:4]) - int(de[:4]) <= 5
        return (s[1], s[0]) if ok else (None, None)
    if s[0] == "enacted":
        return de, s[0]
    if s[0] == "after enacted":
        return (add_period(de, s[1], s[2]), s[0]) if de else (None, None)
    if not dp or not rec.get("promulgation_read") and (not de or not 0 <= days_between(de, dp) <= 60):
        return None, None
    return (dp, s[0]) if s[0] == "promulgated" else (add_period(dp, s[1], s[2]), s[0])


def correct_starts(recs, texts):
    """BPK types Tanggal Berlaku by hand: often blank, the signing date, or a month or year off. The rule's own last
    clause decides."""
    changed = []
    for rid, t in texts.items():
        r = recs[rid]
        if "date_effective" in r.get("checked", ()):
            continue  # a person settled it in curated/overrides.json
        new, kind = stated_start(r, t)
        old = r.get("date_effective")
        if not new or new == old:
            continue
        # "setelah 7 hari terhitung sejak tanggal diundangkan" is the promulgation date + 7: JDIH Kemenkeu dates PMK
        # 50/2026, 68/2026, 98/2025 and the like so; BPK's own count is often a day or two short
        if kind == "promulgated" and old and old not in (r.get("date_enacted"), r.get("date_enacted_bpk")) and not r.get("promulgation_read"):
            continue  # start and promulgation disagree, and nothing shows which of BPK's two fields is the typo
        r["date_effective"], r["date_effective_bpk"] = new, old
        changed.append(rid)
    return changed


# figures without words behind them that both the scan's readings leave wrong, seen on the page image: wrong, right, where
READINGS = json.loads((CURATED / "readings.json").read_text(encoding="utf8"))


def ratifies_perppu(rec):
    return re.search(r"Penetapan\s+Peraturan\s+Pemerintah\s+Pengganti\s+Undang", rec.get("title") or "", re.I)


def parsed(rec, text):
    text = F.paragraphs(F.numbers(F.repair(A.digits(F.capital_i(P.SHEET.sub("", text))))))
    for wrong, right, _ in READINGS.get(rec.get("id"), ()):
        text = text.replace(wrong, right)
    split, amendment = A.split_articles(text), A.parse_amendment(text)
    if ratifies_perppu(rec):
        split["articles"] += A.annex_law(text)
    # headings that stay inside an article ("Ketentuan Pasal 5O diubah ... Pasal 5O"): the order of the articles is no guide there
    names, mentioned = F.article_names(text), F.cited_articles(text)
    for part in [*split["articles"], *(o for o in amendment["ops"] if "raw" in o), *(x for o in amendment["ops"] for x in o["articles"])] if amendment else split["articles"]:
        key = "raw" if "raw" in part else "text"
        part[key] = F.numbers(part[key], names, mentioned, headings=True)
    return {"text": text, "articles": split["articles"], "preamble": split["preamble"][:6000],
            "amendment": amendment, "parse_v": A.PARSE_VERSION}


def text_for(rec, budget):
    """Parsed text, cached per PDF URL. Returns (payload, downloaded?)."""
    if not rec.get("pdf"):
        return None, False
    cache = STATE / "text" / f"{rec['id']}.json"
    # BPK sometimes lists the annex as an archive first (PP 22/2021: "... - Lampiran.7z", then the PDF).
    url = next((u for u in rec["pdf"] if not re.search(r"\.(7z|zip|rar)$", u.split("?")[0], re.I)), rec["pdf"][0])
    key = hashlib.sha1(url.encode()).hexdigest()
    held, turn = None, False
    if cache.exists():
        c = json.loads(cache.read_text("utf8"))
        if c.get("pdf_key") == key:
            held = c
            if "stamped" not in c and P.ocr_available() and P.cached(url).exists():
                c["stamped"] = P.stamped_date(P.cached(url)) if rec["year"] >= 2023 else ""
                cache.write_text(json.dumps(c, ensure_ascii=False), "utf8")
            if c.get("parse_v") != A.PARSE_VERSION:
                c.update(parsed(rec, A.unglue(c["text"])))
                cache.write_text(json.dumps(c, ensure_ascii=False), "utf8")
            # A scan cached before OCR was set up, or read by an older OCR, is read once more.
            # curated/overrides.json can ask for one text to be read again ("reread": a date) after the reader improved,
            # curated/by_image.json for its page images instead of its text layer.
            by_image = bool(rec.get("by_image")) != bool(c.get("by_image"))
            redo_ocr = (((c.get("needs_ocr") or c.get("ocr_pages")) and c.get("ocr") != P.OCR_VERSION or by_image
                         or rec.get("reread") and c.get("reread") != rec["reread"]) and P.ocr_available())
            # From the PDF on disk, so without a download: these, and a text that an older reader left running backwards.
            turn = P.cached(url).exists() and P.ocr_available() and (
                by_image or c.get("reader") != P.READER_VERSION and P.runs_backwards(c["text"]))
            if not turn and (not redo_ocr or budget <= 0):
                return c, False
    if budget <= 0 and not turn:
        return None, False
    try:
        path = P.download(url)
        ex = P.extract(path, by_image=bool(rec.get("by_image")))
    except Exception as e:  # network / corrupt PDF: skip, retry next run
        print(f"  pdf fail {rec['id']}: {e}")
        return held, True
    payload = {"id": rec["id"], "pdf_key": key, "sha1": ex["sha1"], "pages": ex["pages"],
               "ocr_pages": ex["ocr_pages"], "ocr_skipped": ex["ocr_skipped"], "ocr": ex["ocr"], "reader": ex["reader"],
               "needs_ocr": ex["needs_ocr"], "reread": rec.get("reread"),
               "by_image": bool(rec.get("by_image")), **parsed(rec, ex["text"])}
    if P.ocr_available():
        payload["stamped"] = P.stamped_date(path) if rec["year"] >= 2023 else ""  # stamps began in 2024
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(payload, ensure_ascii=False), "utf8")
    return payload, not turn


def amendment_target(texts_rec, rec):
    """The rule whose articles this one changes, or None when there is no single one to merge its text into."""
    m = re.search(r"Perubahan\s+(?:\w+\s+)?atas\s+(.+)", rec.get("title", ""), re.I)
    title = next(iter(extract_citations(m.group(1))), None) if m else None
    listed = [x["target"] for x in rec.get("relations", []) if x["type"].startswith("Mengubah") and x.get("target")]

    def held(i):  # the id we hold it under: a title's "Peraturan Bank Indonesia" reads as PBI, BPK files PERATURANBI
        return next((x for x in listed if x.split("-", 1)[1] == i.split("-", 1)[1]), i)
    am = texts_rec.get("amendment") if texts_rec else None
    if am:
        if am.get("omnibus"):
            return None  # its articles belong to several rules: merged into one of them they would mix laws
        head = A.named_rule(am["target_text"])
        # year and number decide: a title's misspelt form ("Menteri Hukum dan dan Hak ...") is still the same rule
        if head and (title or listed) and all(head.split("-", 1)[1] != x.split("-", 1)[1] for x in [title, *listed] if x):
            return None  # BPK filed another rule's PDF under this record (PMK 9/2026 carries PMK 8/2026's)
        if head:
            return held(head)
    # the title before BPK's list, which also names earlier amendments of the same rule
    return held(title) if title else next(iter(listed), None)


def text_revocations(t):
    """(whole, partial) regulations a text revokes in its closing provisions.

    BPK metadata often lags, e.g. BKPM 5/2025 revoking BKPM 4/2021. Only the first citation of each
    list item is the target (later ones are its amendments), and an item that opens with "Pasal 30",
    "ketentuan mengenai ..." or similar revokes just that part, so the regulation stays in force; so
    does a list of subjects followed by "sebagaimana diatur dalam <the regulation>" (PP 30/2026 revokes
    only the Ministry of Law's fee lines of PP 45/2024), a list that ends "sepanjang mengatur ..." and an
    item with an exception (PP 28/2024 revokes PP 61/2014 "kecuali Pasal 31").
    "dinyatakan tidak berlaku bagi ..." only exempts someone (POJK 16/2024 on one state company).
    """
    whole, partial = set(), set()
    for a in t.get("articles") or D.dictums(t["text"]):
        body, start = mend(a["text"]), 0
        for m in re.finditer(r"dicabut\s+dan\s+(?:(?:di)?nyatakan\s+)?tidak\s+berlaku|"
                             r"dinyatakan\s+tidak\s+berlaku(?:\s+lagi)?(?=\s*(?:[.;]|$))", body, re.I):
            opening = list(re.finditer(r"(?:Pada\s+saat|(?:Dengan|Sejak|Terhitung\s+sejak)\s+(?:mulai\s+)?(?:berlaku|diundangkan)nya)"
                                       r"[^.;:]{0,120}?ini\b(?:\s+mulai\s+berlaku)?\s*[,:;]?", body[start:m.start()], re.I))
            if not opening or re.search(r"\b(?:tidak|belum)\s+$", body[:m.start()], re.I):
                continue  # "tetap berlaku sepanjang tidak dicabut dan dinyatakan tidak berlaku" revokes nothing
            seg, start = body[start + opening[-1].end():m.start()], m.end()
            items = [x for x in re.split(r"(?:^|\s)(?:[a-z]{1,2}|\d{1,2})[.)]\s+(?=\S)|"
                                         r";\s+(?:dan\s+)?(?=(?:Peraturan|Undang-Undang|Keputusan)\s)", seg) if citations(x)]
            # "a. X; b. Y, sepanjang mengatur ..., dicabut" limits the whole list; if items say it one by one, only those
            says = [bool(re.search(r"\bsepanjang\b", x, re.I)) for x in items]
            limited = sum(says) == 1 and says[-1]
            for item in items:
                target, at = citations(item)[0]
                if re.search(r"\bpelaksana(?:an)?\b", item[:at], re.I):
                    continue  # "peraturan pelaksanaan dari UU 13/2003": rules under it, not the act
                (partial if limited or re.search(r"\b(?:sepanjang|kecuali)\b", item, re.I) or re.search(
                    r"Pasal|ketentuan|kebijakan|sebagian|mengenai|Lampiran|Bab\b|(?:sebagaimana|yang)\s+(?:diatur|dimaksud)\s+dalam",
                    item[:at], re.I) else whole).add(target)
    return whole, partial


def rank(form):
    """Level of a kind of rule: one can only be revoked by its own level or a higher one."""
    return (3 if form in ("UU", "UUDRT", "PERPPU") else 2 if form == "PP" else 1 if form in ("PERPRES", "KEPPRES", "INPRES")
            else -1 if form.startswith(("KEP", "KMK", "SE", "PERDIRJEN")) else 0)


def rel_rows(relations):
    """Index rows, once per type and target: BPK repeats some links, and a revocation read from the
    text repeats BPK's own under another label ("PP 30/2026" next to "PP No. 30 Tahun 2026"). A rule we do
    not hold and cannot name an id for is listed by BPK's label alone."""
    seen, rows = set(), []
    for x in relations:
        key = (x["type"], x.get("target") or x["label"])
        if key not in seen:
            seen.add(key)
            rows.append([x["type"], x.get("target"), x["label"]])
    return rows


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf8")


def build(max_text=40, min_relevance=55, summarize_docs=True):
    recs = load_records()
    apply_curated_records(recs)
    bases = settle_amendments(recs)
    settle_partials(recs)
    apply_curated_relations(recs)
    compute_status(recs)
    seeds = set(json.loads((CURATED / "watchlist.json").read_text("utf8"))["ids"])

    for r in recs.values():
        r["topics"] = C.classify(r["title"], r.get("subject"), r.get("abstract"))
        r["relevance"] = C.relevance(r["topics"], r["form"], r["title"])
        r["agency"] = agency_of(r.get("issuer"), r["form"])
        if r["id"] in seeds:
            r["relevance"] = max(r["relevance"], 90)

    # ---- text: seeds and relevant documents first, then amendment chains they touch
    budget = max_text
    texts = {}
    # newest first within a score, so a backlog (OCR of scanned PDFs takes hours) clears from the top
    order = sorted(recs.values(), key=lambda r: r.get("date_enacted") or "", reverse=True)
    order.sort(key=lambda r: (r["id"] not in seeds, -r["relevance"]))
    for r in order:
        # below the bar nothing is downloaded, but a text read on an earlier run (when the record scored
        # higher, or as an amended base) still counts: its diffs and the revocations it states stay current
        low = r["id"] not in seeds and r["relevance"] < min_relevance
        t, downloaded = text_for(r, 0 if low else budget)
        budget -= downloaded
        if t:
            texts[r["id"]] = t
    # amended bases of relevant amendments need text too, regardless of their own score
    for rid in list(texts):
        tgt = amendment_target(texts[rid], recs[rid])
        if tgt and tgt in recs and tgt not in texts:
            t, downloaded = text_for(recs[tgt], max(budget, 1))
            budget -= downloaded
            if t:
                texts[tgt] = t

    print(f"signing or promulgation dates read from the signature page: {len(set(correct_signing(recs, texts)))}")
    print(f"start dates read from the text: {len(correct_starts(recs, texts))}")
    compute_status(recs)
    add_named_amendments(recs, texts)

    # ---- revocations stated in the text itself (a Permen cannot revoke a PP; a PP can revoke a Permen, and one
    # ministry another's rule after a split: Permenkum 24/2026 revokes Permenkumham 13/2020)
    for rid, t in texts.items():
        whole, partial = text_revocations(t)
        for tgt, is_whole in [(x, True) for x in sorted(whole)] + [(x, False) for x in sorted(partial - whole)]:
            tgt = tgt if tgt in recs else tgt.replace("PERBPOM", "PERKABPOM")  # BPK files some under the older name
            r, g = recs[rid], recs.get(tgt)
            if not g or tgt == rid or rank(r["form"]) < rank(g["form"]):
                continue
            if rid in g["revoked_by"]:
                # the signed text limits what BPK files as a full revocation: "ketentuan mengenai Persetujuan Penggunaan
                # Air Tanah ... dalam Permen ESDM 14/2024 dicabut" leaves the rest of that rule in force
                if not is_whole and not from_scan(t) and not any(
                        x.get("source") == "curated" and x.get("target") == rid for x in g["relations"]):
                    link(recs, rid, "Mencabut sebagian", tgt, "text")
                    unrevoke(recs, tgt)
                continue
            g["relations"].append({"type": "Dicabut dengan" if is_whole else "Dicabut sebagian dengan", "target": rid,
                                   "label": f"{r['form']} {r['number_raw']}/{r['year']}", "source": "text"})
            if not any(x.get("target") == tgt for x in r["relations"]):
                r["relations"].append({"type": "Mencabut" if is_whole else "Mencabut sebagian", "target": tgt,
                                       "label": f"{g['form']} {g['number_raw']}/{g['year']}", "source": "text"})
    compute_status(recs)
    fall_with_base(recs, bases)
    compute_status(recs)

    # ---- diffs along amendment chains
    chains = defaultdict(list)
    for rid, t in texts.items():
        tgt = amendment_target(t, recs[rid])
        # an omnibus holds articles of the rules it amends: a number does not tell whose article is meant (UU 4/2026 on UU 4/2023)
        if tgt and t.get("amendment") and not ((texts.get(tgt) or {}).get("amendment") or {}).get("omnibus"):
            chains[tgt].append(rid)
            recs[rid]["amends"] = tgt
    diffs = {}
    for base, amends in chains.items():
        if base not in texts:
            continue
        amends.sort(key=lambda i: recs[i].get("date_enacted") or "")
        cur_articles, prior_text, prior_id = texts[base]["articles"], texts[base]["text"], base
        compared, merged, left = [], [], {}  # an amendment of the annex alone is compared, but leaves the articles as they are
        for aid in amends:
            d = D.diff_amendment_texts(cur_articles, prior_text, texts[aid]["text"])
            if not d or not d["changes"] and not d["annex"]:
                continue  # nothing of it could be read
            consolidated = d.pop("consolidated")
            d.update({"id": aid, "base": base, "prior_version": prior_id,
                      "base_title": recs[base]["title"], "title": recs[aid]["title"],
                      "missing_prior_amendments": [x for x in amendments_of(recs[base])
                                                   if x not in compared and x != aid and older(recs, x, aid)]})
            if d["missing_prior_amendments"]:
                d["confidence"] = "low"
            diffs[aid] = d
            write(OUT / "diffs" / f"{aid}.json", d)
            prior_text, prior_id = texts[aid]["text"], aid
            compared.append(aid)
            if d["changes"]:
                cur_articles = consolidated
                merged.append(aid)
            if nos := D.not_applied(d["changes"]):
                left[aid] = nos
        if merged:
            recs[base]["consolidated_as_of"] = merged[-1]
            write(OUT / "docs" / f"{base}.consolidated.json",
                  {"id": base, "as_of": merged[-1], "not_merged": sorted((x for x in amendments_of(recs[base]) if x not in merged), key=made),
                   "not_applied": left, "articles": cur_articles})

    # Without the parsed-text cache (e.g. on CI) keep what earlier runs already published, unless the amending text is
    # here and is now known to amend another rule, or several, or both texts are here and are no longer merged.
    def misread(aid, base):
        return aid in texts and (base in texts or amendment_target(texts[aid], recs[aid]) != base)
    published_docs = {f.stem for f in (OUT / "docs").glob("*.json") if not f.stem.endswith(".consolidated")}
    for f in (OUT / "diffs").glob("*.json"):
        if f.stem not in diffs and f.stem in recs:
            d = json.loads(f.read_text("utf8"))
            if misread(f.stem, d.get("base")):
                f.unlink()
                continue
            diffs[f.stem] = d
            recs[f.stem].setdefault("amends", d.get("base"))
    for f in (OUT / "docs").glob("*.consolidated.json"):
        base = f.name[:-len(".consolidated.json")]
        if base in recs and not recs[base].get("consolidated_as_of"):
            as_of = json.loads(f.read_text("utf8")).get("as_of")
            if misread(as_of, base):
                f.unlink()
            else:
                recs[base]["consolidated_as_of"] = as_of
    has_text = set(texts) | (published_docs & set(recs))

    for rid, t in texts.items():
        write(OUT / "docs" / f"{rid}.json", {
            "id": rid, "pages": t["pages"], "needs_ocr": t["needs_ocr"], "ocr_pages": t["ocr_pages"],
            "articles": t["articles"], "effective": D.effective_dates(t["text"]),
            "amendment_ops": [{k: o.get(k) for k in ("op", "pasal", "instruction")}
                              for o in (t.get("amendment") or {}).get("ops", [])]})

    # ---- summaries: curated (human-reviewed) beats LLM
    summaries = {}
    for f in (CURATED / "summaries").glob("*.json"):
        s = json.loads(f.read_text("utf8"))
        s["_generated"] = "curated"
        summaries[f.stem] = s
    if summarize_docs:
        import summarize as S
        if S.available():
            todo = [rid for rid in texts if rid not in summaries and recs[rid]["relevance"] >= 70]
            todo.sort(key=lambda i: recs[i].get("date_promulgated") or "", reverse=True)
            for rid in todo[:int(__import__("os").environ.get("REGINTEL_MAX_DOCS", 15))]:
                s = S.summarize(recs[rid], texts[rid], diffs.get(rid), texts[rid]["sha1"])
                if s:
                    summaries[rid] = s
        cache = STATE / "summaries"
        for f in cache.glob("*.json") if cache.exists() else []:
            summaries.setdefault(f.stem, json.loads(f.read_text("utf8")))
    for rid, s in summaries.items():
        write(OUT / "summaries" / f"{rid}.json", s)

    # ---- index
    index = []
    for r in sorted(recs.values(), key=lambda r: (sort_date(r), r["id"]), reverse=True):
        row = {
            "id": r["id"], "f": r["form"], "n": r["number_raw"], "y": r["year"], "t": r["about"],
            "ag": r["agency"], "de": r.get("date_enacted"), "dp": r.get("date_promulgated"),
            "dv": r.get("date_effective"), "st": r["status"], "tp": r["topics"], "rv": r["relevance"],
            "ab": r["amended_by"], "rb": r["revoked_by"], "am": r.get("amends"),
            "rel": rel_rows(r["relations"]),
            "u": r["url"], "pdf": (r.get("pdf") or [None])[0],
            "tx": r["id"] in has_text, "df": r["id"] in diffs, "sm": r["id"] in summaries,
            "ca": r.get("consolidated_as_of"),
        }
        # corrected from the rule's own text or signature page; keep what BPK shows
        row.update({k: r[f] for k, f in (("dvb", "date_effective_bpk"), ("dpb", "date_promulgated_bpk"),
                                         ("deb", "date_enacted_bpk")) if f in r})
        if r.get("source") == "portal":  # not on BPK yet: name the portal, keep the day we first saw it
            row.update(src=r["portal_name"], fs=r.get("first_seen"), dl=r.get("date_listed"))
        index.append(row)
    write(OUT / "index.json", index)

    # ---- alerts: recent + relevant, newest first
    horizon = (dt.date.today() - dt.timedelta(days=120)).isoformat()
    alerts = []
    for r in recs.values():
        d = first_date(r)
        # dates after today are data-entry errors on BPK; they would otherwise pin themselves to the top
        if d < horizon or d > TODAY or r["relevance"] < 50:
            continue
        a = {"id": r["id"], "date": d, "title": r["title"], "status": r["status"], "relevance": r["relevance"],
             "topics": r["topics"], "agency": r["agency"], "effective": r.get("date_effective"),
             "kind": "amendment" if r.get("amends") or any(x["type"] == "Mengubah" for x in r["relations"])
             else ("revocation" if any(x["type"] == "Mencabut" for x in r["relations"]) else "new")}
        if r.get("source") == "portal":
            a["src"] = r["portal_name"]
            if d == r.get("first_seen") and not (r.get("date_enacted") or r.get("date_listed")):
                if r["year"] < dt.date.today().year:
                    continue  # undated and from an earlier year: old news the watcher only now came across
                a["seen"] = True  # the portal shows no date; this is when the watcher first saw it
        if r["id"] in diffs:
            dd = diffs[r["id"]]
            a["diff_headline"] = {
                "modified": sum(c["kind"] == "modified" for c in dd["changes"]),
                "added": sum(c["kind"] == "added" for c in dd["changes"]),
                "deleted": sum(c["kind"] == "deleted" for c in dd["changes"]),
                "annex_rows_changed": sum(1 for x in (dd.get("annex") or {}).get("rows", []) if x["old"] != x["new"]),
            }
        if r["id"] in summaries:
            a["summary"] = summaries[r["id"]].get("summary") or summaries[r["id"]].get("summary_zh")
            a["risk_level"] = summaries[r["id"]].get("risk_level")
        alerts.append(a)
    alerts.sort(key=lambda a: (a["date"], a["relevance"]), reverse=True)
    write(OUT / "alerts.json", alerts)

    counts = defaultdict(int)
    for r in recs.values():
        counts[r["status"]] += 1
    write(OUT / "meta.json", {
        "generated_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "total": len(recs), "with_text": len(has_text), "diffs": len(diffs), "summaries": len(summaries),
        "portal_only": sum(r.get("source") == "portal" for r in recs.values()),
        "status_counts": counts, "agencies": AGENCIES,
        "topics": {k: v[0] for k, v in C.TOPICS.items()},
        "forms": sorted({r["form"] for r in recs.values()}),
        "sources": [{"name": "Database Peraturan BPK", "url": "https://peraturan.bpk.go.id/", "adapter": "live"}]
                   + MINISTRY_SOURCES,
        "bpk_jenis_crawled": list(dict.fromkeys(v[0] for v in BPK_JENIS.values())),
    })
    print(f"index {len(index)} | text {len(texts)} | diffs {len(diffs)} | summaries {len(summaries)} | alerts {len(alerts)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-text", type=int, default=40)
    ap.add_argument("--min-relevance", type=int, default=55)
    ap.add_argument("--no-summarize", action="store_true")
    a = ap.parse_args()
    build(a.max_text, a.min_relevance, not a.no_summarize)
