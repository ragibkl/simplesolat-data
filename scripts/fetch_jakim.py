#!/usr/bin/env python3
"""
Fetch JAKIM (Malaysia) prayer times from e-solat.gov.my.

Fetches per zone per year, splits into monthly files.
1s throttle between requests. Writes to data/prayer-times/MY/{zone}/{year}-{month}.json,
or to the folder that `files` in data/zones/MY.yaml names for the month
(SWK01-12 in 2027: MFSWK01-12).

Usage: python3 scripts/fetch_jakim.py [year]
  Default: current year and next year
"""

import calendar
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import file_zone, month_complete  # noqa: E402
from collections import defaultdict
from datetime import datetime
from urllib.request import Request, urlopen
from urllib.parse import urlencode

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API_URL = "https://www.e-solat.gov.my/index.php"
PROVISIONAL = os.path.join(ROOT, "sources", "provisional.json")

MONTHS = {
    "Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04",
    "May": "05", "Jun": "06", "Jul": "07", "Aug": "08",
    "Sep": "09", "Oct": "10", "Nov": "11", "Dec": "12",
    # JAKIM sometimes returns Malay month abbreviations (3-char prefix)
    "Mac": "03", "Mei": "05", "Ogo": "08", "Okt": "10", "Dis": "12",
}


def parse_zones():
    """Read JAKIM's zone codes from data/zones/MY.yaml: every zone except
    those with a `source:` of their own (e.g. MFSGR01-09, from the Selangor
    mufti), which JAKIM doesn't publish."""
    zones = []
    zones_path = os.path.join(ROOT, "data", "zones", "MY.yaml")
    with open(zones_path) as f:
        for line in f:
            m = re.match(r'\s+- code:\s+(\S+)', line)
            if m:
                zones.append(m.group(1))
            elif re.match(r'\s+source:\s+\S', line) and zones:
                zones.pop()
    return zones


def folders():
    """zone code, month ("YYYY-MM") -> the folder with its files."""
    with open(os.path.join(ROOT, "data", "zones", "MY.yaml")) as f:
        zones = {z["code"]: z for z in yaml.safe_load(f)["zones"]}
    return lambda code, month: file_zone(zones[code], month)


def parse_jakim_date(date_str):
    """Convert '01-Jan-2026' or '01-Ogos-2026' to '2026-01-01'.

    JAKIM returns month names in either English or Malay, and the Malay names
    vary in length (e.g. 'Mac', 'Mei', 'Ogos', 'Disember'). Match a variable
    length token and fall back to its 3-char prefix, which uniquely identifies
    every month in both languages.
    """
    m = re.match(r'(\d{2})-(\w+)-(\d{4})', date_str)
    if not m:
        raise ValueError(f"Cannot parse date: {date_str}")
    day, token, year = m.group(1), m.group(2), m.group(3)
    month = MONTHS.get(token) or MONTHS.get(token[:3])
    if not month:
        raise ValueError(f"Unknown month in date: {date_str}")
    return f"{year}-{month}-{day}"


def parse_time(time_str):
    """Convert 'HH:MM:SS' to 'HH:MM'."""
    return time_str[:5]


# Asr, Maghrib and Isha are always after noon. JAKIM has published some as
# AM (WLY02 2027-05-20..25: Maghrib "06:28:00" between days of 18:28), so
# a time before 12:00 there is taken as PM, with a warning.
PM_FIELDS = ("asr", "maghrib", "isha")


def fix_pm(zone_code, date, field, hhmm):
    hour, minute = int(hhmm[:2]), hhmm[3:5]
    if field in PM_FIELDS and hour < 12:
        fixed = f"{hour + 12:02d}:{minute}"
        print(f"  WARNING: {zone_code} {date}: {field} {hhmm} looks like AM, using {fixed}")
        return fixed
    return hhmm


def fetch_zone_year(zone_code, year):
    """Fetch a full year of prayer times for a zone."""
    params = urlencode({
        "r": "esolatApi/takwimsolat",
        "period": "duration",
        "zone": zone_code,
    })
    url = f"{API_URL}?{params}"
    body = urlencode({
        "datestart": f"{year}-01-01",
        "dateend": f"{year}-12-31",
    }).encode()

    req = Request(url, data=body, headers={
        "User-Agent": "Simplesolat/1.0",
        "Content-Type": "application/x-www-form-urlencoded",
    })

    with urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read())

    status = data.get("status")
    if status == "NO_RECORD!":
        # Year not published yet — return empty list, caller treats as noop
        return None
    if status != "OK!":
        raise RuntimeError(f"JAKIM API error for {zone_code}: {status}")

    return data["prayerTime"]


def main():
    if len(sys.argv) > 1:
        years = [sys.argv[1]]
    else:
        now = datetime.now()
        years = [str(now.year), str(now.year + 1)]

    zones = parse_zones()
    print(f"Found {len(zones)} zones, fetching years: {', '.join(years)}")

    # Months filled from another source until JAKIM publishes them (e.g.
    # Sabah from the state mufti's poster): JAKIM's version replaces them.
    provisional = {}
    if os.path.exists(PROVISIONAL):
        with open(PROVISIONAL) as f:
            provisional = json.load(f)

    folder = folders()

    def month_path(zone_code, year, month):
        name = f"{year}-{month}"
        return os.path.join(ROOT, "data", "prayer-times", "MY", folder(zone_code, name), f"{name}.json")

    def is_final(path, year, month, zone_code):
        return (f"MY/{zone_code}/{year}-{month}" not in provisional
                and month_complete(path, str(year), month, require_field="dhuha"))

    total_written = 0
    total_skipped = 0
    total_fetched = 0

    for year in years:
        for zone_code in zones:
            # Check if all 12 months already exist with full data
            all_complete = all(
                is_final(month_path(zone_code, year, f"{m:02d}"), year, f"{m:02d}", zone_code)
                for m in range(1, 13)
            )
            if all_complete:
                total_skipped += 12
                continue

            # Throttle
            if total_fetched > 0:
                time.sleep(1)

            # Fetch
            try:
                records = fetch_zone_year(zone_code, year)
                total_fetched += 1
            except Exception as e:
                print(f"  ERROR: {zone_code}/{year}: {e}")
                continue

            if records is None:
                # Year not published yet — skip silently, retry next month
                continue

            # Group by month
            by_month = defaultdict(list)
            for r in records:
                date = parse_jakim_date(r["date"])
                month = date[5:7]
                fields = ("imsak", "fajr", "syuruk", "dhuha", "dhuhr", "asr", "maghrib", "isha")
                record = {"date": date}
                for field in fields:
                    record[field] = fix_pm(zone_code, date, field, parse_time(r[field]))
                by_month[month].append(record)

            # Write per-month files
            for month in sorted(by_month.keys()):
                out_path = month_path(zone_code, year, month)
                if is_final(out_path, year, month, zone_code):
                    total_skipped += 1
                    continue

                # Don't write partial months
                expected_days = calendar.monthrange(int(year), int(month))[1]
                if len(by_month[month]) < expected_days:
                    continue

                prayer_times = sorted(by_month[month], key=lambda r: r["date"])

                # Validate
                for pt in prayer_times:
                    times = [pt['imsak'], pt['fajr'], pt['syuruk'], pt['dhuha'], pt['dhuhr'], pt['asr'], pt['maghrib'], pt['isha']]
                    for i in range(len(times) - 1):
                        if times[i] >= times[i + 1]:
                            print(f"  WARNING: {zone_code} {pt['date']}: times not in order")
                            break

                os.makedirs(os.path.dirname(out_path), exist_ok=True)
                with open(out_path, 'w') as f:
                    json.dump(prayer_times, f, indent=2)
                    f.write('\n')
                if provisional.pop(f"MY/{zone_code}/{year}-{month}", None):
                    print(f"  {zone_code}/{year}-{month}: JAKIM's timetable replaces the provisional one")

                total_written += 1

            print(f"  {zone_code}/{year}: {len(records)} days → {len(by_month)} months")

    with open(PROVISIONAL, "w") as f:
        json.dump(provisional, f, indent=2)
        f.write("\n")

    print(f"\nDone: {total_written} written, {total_skipped} skipped, {total_fetched} API calls")


if __name__ == '__main__':
    main()
