#!/usr/bin/env python3
"""
Watch e-Solat's zone list for changes: new or removed zone codes, or a
zone's description changing (its districts).

JAKIM told us (18 Nov 2026) that e-Solat will move Selangor to 9 district
zones following Jabatan Mufti Negeri Selangor, without a date. fetch_jakim.py
only fetches zones we already know, so new codes would otherwise go unseen.

The list is the zone dropdown on e-Solat's prayer-times page. The dropdown
lags behind the timetables (Selangor's SGR04-09 had 2027 timetables while
the dropdown still showed SGR01-03, December 2026), so the next two codes of
each prefix (until two in a row have none) are also tried on the timetable
endpoint. The last seen list is
in sources/jakim/esolat_zones.json ("zones": dropdown, "timetable_only":
codes with timetables but not in the dropdown).

Usage: python3 scripts/check_esolat_zones.py [--update]
  Prints the differences. Exit 0: unchanged; 1: changed; 2: couldn't read
  the list. --update saves the current list as the last seen one.
"""

import datetime
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAPSHOT = os.path.join(ROOT, "sources", "jakim", "esolat_zones.json")
PAGE = "https://www.e-solat.gov.my/index.php?siteId=24&pageId=24"
# <option value='SGR01' data-parent='10' class='hs'>SGR01 - Gombak, ...</option>
OPTION = re.compile(r"value='([A-Z]{3,5}\d{2})'[^>]*>\s*\1\s*-\s*([^<]*)<")
MIN_ZONES = 50  # fewer means the page changed shape, not the zones
TIMETABLE = "https://www.e-solat.gov.my/index.php?r=esolatApi/takwimsolat&period=duration&zone={}"


def current_zones():
    req = urllib.request.Request(PAGE, headers={"User-Agent": "Simplesolat/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        page = resp.read().decode("utf-8", "replace")
    zones = {}
    for code, desc in OPTION.findall(page):
        zones[code] = re.sub(r"\s+", " ", desc).strip()
    return zones


def has_timetable(code):
    """True if e-Solat has a timetable for the code this year or next."""
    year = datetime.date.today().year
    for y in (year, year + 1):
        body = urllib.parse.urlencode({"datestart": f"{y}-01-01", "dateend": f"{y}-01-01"}).encode()
        req = urllib.request.Request(TIMETABLE.format(code), data=body,
                                     headers={"User-Agent": "Simplesolat/1.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            if json.loads(resp.read()).get("status") == "OK!":
                return True
        time.sleep(1)
    return False


def probe_next_codes(known):
    """Codes with timetables beyond the highest known number of each prefix."""
    highest = {}
    for code in known:
        prefix, num = code[:-2], int(code[-2:])
        highest[prefix] = max(highest.get(prefix, 0), num)
    found = set()
    for prefix, top in sorted(highest.items()):
        num, misses = top + 1, 0
        while misses < 2 and num < 100:  # stop after two codes in a row without
            code = f"{prefix}{num:02d}"
            if has_timetable(code):
                found.add(code)
                misses = 0
            else:
                misses += 1
            num += 1
    return found


def main():
    update = "--update" in sys.argv[1:]
    try:
        now = current_zones()
    except Exception as e:  # network or server error
        print(f"Couldn't read e-Solat's zone list: {e}")
        sys.exit(2)
    if len(now) < MIN_ZONES:
        print(f"Only {len(now)} zones found on {PAGE}: the page may have changed")
        sys.exit(2)

    before, before_extra = {}, set()
    if os.path.exists(SNAPSHOT):
        with open(SNAPSHOT) as f:
            saved = json.load(f)
        before = saved.get("zones", saved)  # older files: the dropdown only
        before_extra = set(saved.get("timetable_only", []))

    try:
        extra = (before_extra | probe_next_codes(set(now) | before_extra)) - set(now)
    except Exception as e:
        print(f"Couldn't probe e-Solat's timetables: {e}")
        sys.exit(2)
    new_extra = sorted(extra - before_extra)
    for c in new_extra:
        print(f"NEW      {c}: has timetables, not in the dropdown yet")

    added = sorted(set(now) - set(before))
    removed = sorted(set(before) - set(now))
    changed = sorted(c for c in set(now) & set(before) if now[c] != before[c])
    for c in added:
        print(f"NEW      {c}: {now[c]}")
    for c in removed:
        print(f"REMOVED  {c}: {before[c]}")
    for c in changed:
        print(f"CHANGED  {c}: {before[c]!r} -> {now[c]!r}")
    if not (added or removed or changed or new_extra):
        print(f"e-Solat zone list unchanged ({len(now)} zones, {len(extra)} more with timetables only)")

    if update:
        os.makedirs(os.path.dirname(SNAPSHOT), exist_ok=True)
        with open(SNAPSHOT, "w") as f:
            json.dump({"zones": dict(sorted(now.items())), "timetable_only": sorted(extra)},
                      f, indent=2, ensure_ascii=False)
            f.write("\n")
        print(f"Saved {len(now)} zones to {os.path.relpath(SNAPSHOT, ROOT)}")
    sys.exit(1 if (added or removed or changed or new_extra) and not update else 0)


if __name__ == "__main__":
    main()
