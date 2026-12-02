#!/usr/bin/env python3
"""
Fetch MUIS (Singapore) prayer times from data.gov.sg CKAN API.

Single bulk fetch, writes to data/prayer-times/SG/SGP01/{year}-{month}.json.
Requires MUIS_API_KEY env var for higher rate limits.

Usage: python3 scripts/fetch_muis.py
"""

import calendar
import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime
from urllib.request import Request, urlopen

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import month_complete  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API_URL = "https://data.gov.sg/api/action/datastore_search"
RESOURCE_ID = "d_a6a206cba471fe04b62dd886ef5eaf22"
ZONE_CODE = "SGP01"
PROVISIONAL = os.path.join(ROOT, "sources", "provisional.json")


def parse_time_12h(time_str, is_pm):
    """Convert MUIS time (12-hour without AM/PM) to HH:MM 24-hour."""
    h, m = map(int, time_str.strip().split(':'))
    if is_pm and h < 12:
        h += 12
    return f"{h:02d}:{m:02d}"


def subtract_minutes(time_24h, minutes):
    """Subtract minutes from a HH:MM time string."""
    h, m = map(int, time_24h.split(':'))
    total = h * 60 + m - minutes
    if total < 0:
        total += 24 * 60
    return f"{total // 60:02d}:{total % 60:02d}"


def fetch_all_records():
    """Fetch all prayer time records from MUIS API."""
    api_key = os.environ.get("MUIS_API_KEY", "")

    url = f"{API_URL}?resource_id={RESOURCE_ID}&limit=1100"
    req = Request(url, headers={"User-Agent": "Simplesolat/1.0"})
    if api_key:
        req.add_header("x-api-key", api_key)

    with urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read())

    if not data.get("success"):
        raise RuntimeError(f"MUIS API error: {data}")

    return data["result"]["records"]


def main():
    api_key = os.environ.get("MUIS_API_KEY", "")
    if not api_key:
        print("WARNING: MUIS_API_KEY not set, may be rate limited")

    # Months filled from MUIS's PDF (scripts/fetch_muis_pdf.py) until
    # data.gov.sg publishes them: data.gov.sg's version replaces them.
    provisional = {}
    if os.path.exists(PROVISIONAL):
        with open(PROVISIONAL) as f:
            provisional = json.load(f)

    def is_final(path, year, month):
        return (f"SG/{ZONE_CODE}/{year}-{month}" not in provisional
                and month_complete(path, str(year), month))

    # Check if current year and next year are fully populated
    now = datetime.now()
    years_to_check = [now.year, now.year + 1]
    out_dir = os.path.join(ROOT, "data", "prayer-times", "SG", ZONE_CODE)
    all_complete = all(
        is_final(os.path.join(out_dir, f"{y}-{m:02d}.json"), y, f"{m:02d}")
        for y in years_to_check
        for m in range(1, 13)
    )
    if all_complete:
        print(f"All months for {years_to_check[0]}-{years_to_check[1]} already exist, skipping fetch")
        return

    print("Fetching MUIS prayer times...")
    records = fetch_all_records()
    print(f"  Fetched {len(records)} records")

    # Group by year-month
    by_month = defaultdict(list)
    for r in records:
        date = r["Date"]  # "2024-01-01"
        year_month = date[:7]  # "2024-01"
        by_month[year_month].append(r)

    total_written = 0
    total_skipped = 0

    for year_month in sorted(by_month.keys()):
        year, month = year_month.split("-")
        out_dir = os.path.join(ROOT, "data", "prayer-times", "SG", ZONE_CODE)
        out_path = os.path.join(out_dir, f"{year}-{month}.json")

        if is_final(out_path, year, month):
            total_skipped += 1
            continue

        # Don't write partial months
        expected_days = calendar.monthrange(int(year), int(month))[1]
        if len(by_month[year_month]) < expected_days:
            continue

        month_records = sorted(by_month[year_month], key=lambda r: r["Date"])

        prayer_times = []
        for r in month_records:
            subuh = parse_time_12h(r["Subuh"], is_pm=False)
            syuruk = parse_time_12h(r["Syuruk"], is_pm=False)
            zohor = parse_time_12h(r["Zohor"], is_pm=True)
            asar = parse_time_12h(r["Asar"], is_pm=True)
            maghrib = parse_time_12h(r["Maghrib"], is_pm=True)
            isyak = parse_time_12h(r["Isyak"], is_pm=True)
            imsak = subtract_minutes(subuh, 10)

            prayer_times.append({
                "date": r["Date"],
                "imsak": imsak,
                "fajr": subuh,
                "syuruk": syuruk,
                "dhuhr": zohor,
                "asr": asar,
                "maghrib": maghrib,
                "isha": isyak,
            })

        # Validate
        errors = 0
        for pt in prayer_times:
            times = [pt['imsak'], pt['fajr'], pt['syuruk'], pt['dhuhr'], pt['asr'], pt['maghrib'], pt['isha']]
            for i in range(len(times) - 1):
                if times[i] >= times[i + 1]:
                    print(f"  WARNING: {pt['date']}: times not in order")
                    errors += 1
                    break

        os.makedirs(out_dir, exist_ok=True)
        with open(out_path, 'w') as f:
            json.dump(prayer_times, f, indent=2)
            f.write('\n')

        total_written += 1
        print(f"  SGP01/{year}-{month}.json: {len(prayer_times)} days")
        if provisional.pop(f"SG/{ZONE_CODE}/{year}-{month}", None):
            print(f"  SGP01/{year}-{month}: data.gov.sg replaces the provisional month")

    with open(PROVISIONAL, "w") as f:
        json.dump(dict(sorted(provisional.items())), f, indent=2)
        f.write("\n")

    print(f"\nDone: {total_written} written, {total_skipped} skipped")


if __name__ == '__main__':
    main()
