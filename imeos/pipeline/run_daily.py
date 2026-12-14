"""Daily job: crawl BPK for the current + previous year, refresh the watchlist, read the ministry
portals for regulations BPK does not have yet, rebuild site data.

Run on the owner's PC by run_local.ps1 (BPK blocks cloud runners); safe to run by hand.
"""
import datetime as dt
import json
from pathlib import Path

import build_site
import crawl_bpk
import crawl_portals
import seeds

HERE = Path(__file__).parent
# Business-relevant central forms, core ones first (the detail cap below is spent in this order).
# The rest of BPK_JENIS (generic or rarely used forms) is crawled when the last full crawl is a
# week old, or with --all.
DAILY_JENIS = [8, 9, 10, 11, 42, 67, 69, 75, 280, 105, 217, 106, 278, 46, 272, 289, 182, 230, 199, 297, 195, 196, 267,
               80, 212, 78, 79, 225, 214, 134, 147, 139, 48, 111, 296, 292, 282, 208, 12, 13]
MAX_DETAILS = 400  # detail pages per run; a backlog (PC asleep for days, a new type) spreads over runs
FULL_MARK = HERE / "state" / "last_full_crawl.txt"


def full_due():
    try:
        last = dt.date.fromisoformat(FULL_MARK.read_text("utf8").strip())
    except (OSError, ValueError):
        return True
    return (dt.date.today() - last).days >= 7


def main(all_jenis=False):
    year = dt.date.today().year
    full = all_jenis or full_due()
    jenis = DAILY_JENIS + [j for j in crawl_bpk.BPK_JENIS if j not in DAILY_JENIS] if full else DAILY_JENIS
    # list pages are cheap; details are only re-fetched when new or older than refresh-days
    try:
        changes = crawl_bpk.crawl(jenis, [year, year - 1], refresh_days=30, max_details=MAX_DETAILS)
        if full:
            FULL_MARK.write_text(dt.date.today().isoformat(), "utf8")
        seeds.run()
    except crawl_bpk.Blocked as e:
        # Happens on GitHub-hosted runners; run this script from a residential connection instead.
        print(f"BPK blocked this machine ({e}); skipping crawl, rebuilding from committed state")
        changes = []
    try:  # after BPK, so that whatever BPK published today is not kept as a portal copy
        changes += crawl_portals.crawl()
    except Exception as e:  # the portals are a bonus; never let them stop the daily build
        print(f"portal watch failed: {type(e).__name__}: {e}")
    log = HERE / "state" / "changes_log.jsonl"
    with log.open("a", encoding="utf8") as f:
        for ch in changes:
            f.write(json.dumps({**ch, "seen": dt.date.today().isoformat()}, ensure_ascii=False) + "\n")
    build_site.build(max_text=60)
    print(f"daily done: {len(changes)} changes")


if __name__ == "__main__":
    import sys
    main("--all" in sys.argv)
