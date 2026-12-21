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
import datetime as dt
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

import articles as A
import classify as C
import diff as D
import parse_pdf as P
from normalize import extract_citations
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
    recs = {}
    for f in (STATE / "bpk").glob("*.json"):
        r = json.loads(f.read_text("utf8"))
        if not r.get("year"):
            continue
        prev = recs.get(r["id"])
        if prev is None or r["fetched_at"] > prev["fetched_at"]:
            recs[r["id"]] = r
    # Regulations a ministry portal lists but BPK does not have yet (crawl_portals.py)
    for f in (STATE / "portal").glob("*.json") if (STATE / "portal").exists() else []:
        r = json.loads(f.read_text("utf8"))
        if r["id"] not in recs:
            recs[r["id"]] = r
    return recs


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
    curated/overrides.json: fields a source states wrongly, e.g. BPK's Tanggal Berlaku set to the signing date."""
    path = CURATED / "records.json"
    for c in json.loads(path.read_text("utf8")) if path.exists() else []:
        if c["id"] not in recs:
            recs[c["id"]] = {k: v for k, v in c.items() if k != "why"}
    path = CURATED / "overrides.json"
    for c in json.loads(path.read_text("utf8")) if path.exists() else []:
        if c["id"] in recs:
            recs[c["id"]].update(c["set"])


def apply_curated_relations(recs):
    """Relations a person read in the text that no source states as data, e.g. a PP revoking an agency
    regulation (text_revocations only links documents of the same form). See curated/relations.json."""
    path = CURATED / "relations.json"
    for c in json.loads(path.read_text("utf8")) if path.exists() else []:
        src, tgt = recs.get(c["source"]), recs.get(c["target"])
        if src and tgt and not any(x.get("target") == c["target"] for x in src["relations"]):
            num = tgt["number_raw"]  # "26/PMK.010/2022" already carries its year
            label = f"{tgt['form']} {num}" if num.endswith(f"/{tgt['year']}") else f"{tgt['form']} {num}/{tgt['year']}"
            src["relations"].append({"type": c["type"], "target": c["target"], "source": "curated", "label": label})


def compute_status(recs):
    """Merge forward relations (from each record) with reverse edges (from others)."""
    inbound = defaultdict(list)
    for r in recs.values():
        for rel in r.get("relations", []):
            if rel.get("target"):
                inbound[rel["target"]].append((rel["type"], r["id"]))
    for rid, r in recs.items():
        types = {t for t, _ in inbound.get(rid, [])} | {x["type"] for x in r.get("relations", [])}
        amended_by = sorted({x["target"] for x in r["relations"] if x["type"] == "Diubah dengan" and x.get("target")}
                            | {src for t, src in inbound.get(rid, []) if t == "Mengubah"})
        revoked_by = sorted({x["target"] for x in r["relations"] if x["type"] == "Dicabut dengan" and x.get("target")}
                            | {src for t, src in inbound.get(rid, []) if t == "Mencabut"})
        partial = "Dicabut sebagian dengan" in types or any(t == "Mencabut sebagian" for t, _ in inbound.get(rid, []))
        if revoked_by or r.get("status_bpk") == "Tidak Berlaku":
            status = "revoked"
        elif r.get("date_effective") and r["date_effective"] > TODAY:
            status = "not_yet_effective"
        elif partial:
            status = "partially_revoked"
        elif amended_by:
            status = "amended"
        else:
            status = "in_force" if r.get("status_bpk") == "Berlaku" else "unknown"
        r["status"], r["amended_by"], r["revoked_by"] = status, amended_by, revoked_by


def text_for(rec, budget):
    """Parsed text, cached per PDF URL. Returns (payload, downloaded?)."""
    if not rec.get("pdf"):
        return None, False
    cache = STATE / "text" / f"{rec['id']}.json"
    # BPK sometimes lists the annex as an archive first (PP 22/2021: "... - Lampiran.7z", then the PDF).
    url = next((u for u in rec["pdf"] if not re.search(r"\.(7z|zip|rar)$", u.split("?")[0], re.I)), rec["pdf"][0])
    key = hashlib.sha1(url.encode()).hexdigest()
    if cache.exists():
        c = json.loads(cache.read_text("utf8"))
        if c.get("pdf_key") == key:
            # A scan cached before OCR was set up, or read by an older OCR, is read once more.
            redo_ocr = ((c.get("needs_ocr") or c.get("ocr_pages")) and c.get("ocr") != P.OCR_VERSION
                        and P.ocr_available())
            if not redo_ocr or budget <= 0:
                return c, False
    if budget <= 0:
        return None, False
    try:
        ex = P.extract(P.download(url))
    except Exception as e:  # network / corrupt PDF: skip, retry next run
        print(f"  pdf fail {rec['id']}: {e}")
        return None, True
    split = A.split_articles(ex["text"])
    payload = {"id": rec["id"], "pdf_key": key, "sha1": ex["sha1"], "pages": ex["pages"],
               "ocr_pages": ex["ocr_pages"], "ocr_skipped": ex["ocr_skipped"], "ocr": ex["ocr"],
               "needs_ocr": ex["needs_ocr"], "text": ex["text"],
               "articles": split["articles"], "preamble": split["preamble"][:6000],
               "amendment": A.parse_amendment(ex["text"])}
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(payload, ensure_ascii=False), "utf8")
    return payload, True


def amendment_target(texts_rec, rec):
    am = texts_rec.get("amendment") if texts_rec else None
    if am:
        cites = extract_citations(am["target_text"])
        if cites:
            return cites[0]
    for rel in rec.get("relations", []):
        if rel["type"] == "Mengubah" and rel.get("target"):
            return rel["target"]
    m = re.search(r"Perubahan\s+(?:\w+\s+)?atas\s+(.+)", rec.get("title", ""), re.I)
    if m:
        cites = extract_citations(m.group(1))
        if cites:
            return cites[0]
    return None


def text_revocations(t):
    """(whole, partial) regulations a text revokes in its closing provisions.

    BPK metadata often lags, e.g. BKPM 5/2025 revoking BKPM 4/2021. Only the first citation of each
    list item is the target (later ones are its amendments), and an item that opens with "Pasal 30",
    "ketentuan mengenai ..." or similar revokes just that part, so the regulation stays in force; so
    does a list of subjects followed by "sebagaimana diatur dalam <the regulation>" (PP 30/2026 revokes
    only the Ministry of Law's fee lines of PP 45/2024).
    """
    body = "\n".join(a["text"] for a in t.get("articles", []))
    whole, partial = set(), set()
    for m in re.finditer(r"dicabut\s+dan\s+dinyatakan\s+tidak\s+berlaku", body, re.I):
        seg = body[max(0, m.start() - 2500):m.start()]
        k = seg.rfind("Pada saat")
        if k < 0:
            continue
        seg = seg[k:]
        head = re.search(r"mulai\s+berlaku\s*,?", seg, re.I)
        seg = seg[head.end():] if head else seg
        for item in re.split(r"(?:^|\s)[a-z]\.\s+", seg):
            cites = extract_citations(item)
            if not cites:
                continue
            start = re.search(r"(?:Undang|Peraturan|Keputusan)\S*\s+\S+\s+\S*\s*(?:Nomor|No\.)", item)
            prefix = item[:start.start()] if start else item
            (partial if re.search(r"Pasal|ketentuan|kebijakan|sebagian|mengenai|Lampiran|Bab\b|"
                                 r"(?:sebagaimana|yang)\s+(?:diatur|dimaksud)\s+dalam", prefix, re.I) else whole).add(cites[0])
    return whole, partial


def rel_rows(relations):
    """Index rows, once per type and target: BPK repeats some links, and a revocation read from the
    text repeats BPK's own under another label ("PP 30/2026" next to "PP No. 30 Tahun 2026")."""
    seen, rows = set(), []
    for x in relations:
        if x.get("target") and (x["type"], x["target"]) not in seen:
            seen.add((x["type"], x["target"]))
            rows.append([x["type"], x["target"], x["label"]])
    return rows


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf8")


def build(max_text=40, min_relevance=55, summarize_docs=True):
    recs = load_records()
    apply_curated_records(recs)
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

    # ---- revocations stated in the text itself (same form only: a Permen cannot revoke a PP)
    for rid, t in texts.items():
        whole, partial = text_revocations(t)
        for tgt, is_whole in [(x, True) for x in whole] + [(x, False) for x in partial - whole]:
            r, g = recs[rid], recs.get(tgt)
            if not g or tgt == rid or g["form"] != r["form"] or rid in g["revoked_by"]:
                continue
            if is_whole:
                g["revoked_by"] = sorted(set(g["revoked_by"]) | {rid})
                g["status"] = "revoked"
            elif g["status"] in ("in_force", "amended"):
                g["status"] = "partially_revoked"
            g["relations"].append({"type": "Dicabut dengan" if is_whole else "Dicabut sebagian dengan", "target": rid,
                                   "label": f"{r['form']} {r['number_raw']}/{r['year']}", "source": "text"})
            if not any(x.get("target") == tgt for x in r["relations"]):
                r["relations"].append({"type": "Mencabut" if is_whole else "Mencabut sebagian", "target": tgt,
                                       "label": f"{g['form']} {g['number_raw']}/{g['year']}", "source": "text"})

    # ---- diffs along amendment chains
    chains = defaultdict(list)
    for rid, t in texts.items():
        tgt = amendment_target(t, recs[rid])
        if t.get("amendment") and tgt:
            chains[tgt].append(rid)
            recs[rid]["amends"] = tgt
    diffs = {}
    for base, amends in chains.items():
        if base not in texts:
            continue
        amends.sort(key=lambda i: recs[i].get("date_enacted") or "")
        cur_articles, prior_text, prior_id = texts[base]["articles"], texts[base]["text"], base
        for aid in amends:
            d = D.diff_amendment_texts(cur_articles, prior_text, texts[aid]["text"])
            if not d:
                continue
            consolidated = d.pop("consolidated")
            d.update({"id": aid, "base": base, "prior_version": prior_id,
                      "base_title": recs[base]["title"], "title": recs[aid]["title"],
                      "missing_prior_amendments": [x for x in recs[base].get("amended_by", [])
                                                   if x not in amends and
                                                   (recs.get(x, {}).get("date_enacted") or "") < (recs[aid].get("date_enacted") or "")]})
            if d["missing_prior_amendments"]:
                d["confidence"] = "low"
            diffs[aid] = d
            write(OUT / "diffs" / f"{aid}.json", d)
            cur_articles, prior_text, prior_id = consolidated, texts[aid]["text"], aid
        write(OUT / "docs" / f"{base}.consolidated.json",
              {"id": base, "as_of": prior_id, "articles": cur_articles})
        recs[base]["consolidated_as_of"] = prior_id

    # Without the parsed-text cache (e.g. on CI) keep what earlier runs already published.
    published_docs = {f.stem for f in (OUT / "docs").glob("*.json") if not f.stem.endswith(".consolidated")}
    for f in (OUT / "diffs").glob("*.json"):
        if f.stem not in diffs and f.stem in recs:
            d = json.loads(f.read_text("utf8"))
            diffs[f.stem] = d
            recs[f.stem].setdefault("amends", d.get("base"))
    for f in (OUT / "docs").glob("*.consolidated.json"):
        base = f.name[:-len(".consolidated.json")]
        if base in recs and not recs[base].get("consolidated_as_of"):
            recs[base]["consolidated_as_of"] = json.loads(f.read_text("utf8")).get("as_of")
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
