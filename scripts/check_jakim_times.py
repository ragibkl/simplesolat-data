#!/usr/bin/env python3
"""
Compare our JAKIM (Malaysia) times with what e-Solat publishes now.

fetch_jakim.py skips months that are already complete, so it doesn't see
JAKIM's later corrections (PRK07's 2027 syuruk and maghrib were corrected
after our October 2026 fetch). This checks every JAKIM zone from today to the
end of next year. It only reports: e-Solat has mistakes of its own, so a
person decides which side is right.

  To take e-Solat's times: delete the month files listed, then run
    python3 scripts/fetch_jakim.py
  To keep ours: python3 scripts/check_jakim_times.py --keep ZONE [ZONE ...]
    saves those zones' differences in sources/jakim/kept_differences.json, so
    they aren't reported again unless e-Solat's time changes.

Not compared: months we don't have yet, and provisional ones
(sources/provisional.json); fetch_jakim.py fills those.

Usage: python3 scripts/check_jakim_times.py [--keep ZONE [ZONE ...]]
  Exit 0: no differences; 3: differences found; 2: none found, but some
  zones couldn't be read.
"""

import contextlib
import datetime
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_jakim import (  # noqa: E402
    PROVISIONAL, ROOT, fetch_zone_year, fix_pm, folders, parse_jakim_date, parse_time, parse_zones,
)

KEPT = os.path.join(ROOT, "sources", "jakim", "kept_differences.json")
FIELDS = ("imsak", "fajr", "syuruk", "dhuha", "dhuhr", "asr", "maghrib", "isha")
MYT = datetime.timezone(datetime.timedelta(hours=8))


def load(path, default):
    if not os.path.exists(path):
        return default
    with open(path) as f:
        return json.load(f)


def fetch(zone, year, tries=3):
    for attempt in range(1, tries + 1):
        try:
            return fetch_zone_year(zone, year)
        except Exception:
            if attempt == tries:
                raise
            time.sleep(10 * attempt)


def compare(zone, records, provisional, today, folder):
    """[(date, field, ours, e-Solat's)] from today on."""
    months, diffs = {}, []
    for r in records:
        date = parse_jakim_date(r["date"])
        if date < today:
            continue
        month = date[:7]
        if month not in months:
            path = os.path.join(ROOT, "data", "prayer-times", "MY", folder(zone, month), f"{month}.json")
            rows = [] if f"MY/{zone}/{month}" in provisional else load(path, [])
            months[month] = {row["date"]: row for row in rows}
        ours = months[month].get(date)
        if ours is None:
            continue
        for field in FIELDS:
            theirs = fix_pm(zone, date, field, parse_time(r[field]))
            if ours.get(field) != theirs:
                diffs.append((date, field, ours.get(field), theirs))
    return diffs


def report(zone, diffs):
    """One line per prayer and year, however many days differ."""
    groups = {}
    for d in diffs:
        groups.setdefault((d[0][:4], d[1]), []).append(d)
    for (_, field), ds in groups.items():
        date, _, ours, theirs = ds[0]
        if len(ds) == 1:
            print(f"{zone} {date} {field}: ours {ours}, e-Solat {theirs}")
        else:
            print(f"{zone} {date} to {ds[-1][0]} {field}, {len(ds)} days: "
                  f"first day ours {ours}, e-Solat {theirs}")


def main():
    args = sys.argv[1:]
    if args and (args[0] != "--keep" or len(args) < 2):
        sys.exit("Usage: check_jakim_times.py [--keep ZONE [ZONE ...]]")
    keep = args[1:]
    zones = parse_zones()
    folder = folders()
    unknown = sorted(set(keep) - set(zones))
    if unknown:
        sys.exit(f"Not JAKIM zones: {', '.join(unknown)}")

    today = datetime.datetime.now(MYT).date()
    provisional = load(PROVISIONAL, {})
    kept = load(KEPT, {})  # "zone/date/field" -> e-Solat's time we didn't take
    found, compared, failed = 0, 0, []

    for zone in keep or zones:
        diffs = []
        for year in (today.year, today.year + 1):
            try:
                records = fetch(zone, year)
                if records:  # None: year not published yet
                    compared += 1
                    with contextlib.redirect_stdout(sys.stderr):  # fix_pm warnings
                        diffs += compare(zone, records, provisional, today.isoformat(), folder)
            except Exception as e:
                failed.append(f"{zone}/{year}")
                print(f"{zone}/{year}: {e}", file=sys.stderr)
            time.sleep(1)
        diffs = [d for d in diffs if kept.get(f"{zone}/{d[0]}/{d[1]}") != d[3]]
        report(zone, diffs)
        found += len(diffs)
        if keep:
            kept.update({f"{zone}/{d[0]}/{d[1]}": d[3] for d in diffs})

    if failed:
        print(f"Couldn't read: {', '.join(failed)}")
    if keep:
        with open(KEPT, "w") as f:
            json.dump(dict(sorted(kept.items())), f, indent=2)
            f.write("\n")
        print(f"Saved {found} differences to {os.path.relpath(KEPT, ROOT)}")
        sys.exit(2 if failed else 0)
    if not found:
        print(f"No differences ({compared} zone-years compared)")
    sys.exit(3 if found else 2 if failed or not compared else 0)


if __name__ == "__main__":
    main()
