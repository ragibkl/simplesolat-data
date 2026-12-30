#!/usr/bin/env python3
"""
Fetch EQuran.id (Indonesia) prayer times.

Per zone per month, parallel fetching (10 workers).
Writes to data/prayer-times/ID/{zone}/{year}-{month}.json.
Reads zone list from data/zones/ID.yaml.

Usage: python3 scripts/fetch_equran.py [year]
  Default: current year and next year
"""

import calendar
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import month_complete  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API_URL = "https://equran.id/api/v2/shalat"


def parse_zones():
    """Read ID zones from data/zones/ID.yaml. Returns list of {code, state, location}."""
    zones = []
    zones_path = os.path.join(ROOT, "data", "zones", "ID.yaml")
    current = {}
    with open(zones_path) as f:
        for line in f:
            m = re.match(r'\s+- code:\s+(\S+)', line)
            if m:
                if current:
                    zones.append(current)
                current = {'code': m.group(1)}
                continue
            m = re.match(r'\s+state:\s+(.+)', line)
            if m:
                current['state'] = m.group(1).strip()
                continue
            m = re.match(r'\s+location:\s+(.+)', line)
            if m:
                current['location'] = m.group(1).strip()
                continue
    if current:
        zones.append(current)
    return zones


def fetch_month(provinsi, kabkota, bulan, tahun):
    """Fetch one month of prayer times. Returns its list of days, empty when
    the month isn't published. Raises when the request fails, so a change on
    their side isn't mistaken for "not published yet"."""
    query = urlencode({
        "provinsi": provinsi,
        "kabkota": kabkota,
        "bulan": bulan,
        "tahun": tahun,
    })
    req = Request(f"{API_URL}?{query}", headers={"User-Agent": "Simplesolat/1.0"})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read())
            break
        except HTTPError as e:
            text = e.read()[:300].decode(errors="replace")
            # Unknown places are 404 too, but don't start with "Jadwal".
            if e.code == 404 and '"message":"Jadwal shalat' in text:
                return []
            if (e.code < 500 and e.code != 429) or attempt == 2:
                raise RuntimeError(f"HTTP {e.code} {text}") from None
        except OSError:
            if attempt == 2:
                raise
        time.sleep(5 * (attempt + 1))
    if data.get("code") != 200:
        raise RuntimeError(f"code {data.get('code')}: {data.get('message')}")
    return data["data"]["jadwal"]


def process_task(zone, year, month):
    """Fetch and convert one zone-month. Returns (zone_code, year, month, prayer_times) or None."""
    code = zone['code']
    out_dir = os.path.join(ROOT, "data", "prayer-times", "ID", code)
    out_path = os.path.join(out_dir, f"{year}-{month:02d}.json")

    # Files written before Dhuha was kept get re-fetched.
    if month_complete(out_path, str(year), f"{month:02d}", require_field="dhuha"):
        return "skipped"

    records = fetch_month(zone['state'], zone['location'], month, year)
    if not records:
        return "empty"

    # Don't write partial months
    expected_days = calendar.monthrange(year, month)[1]
    if len(records) < expected_days:
        return "empty"

    prayer_times = []
    for r in records:
        prayer_times.append({
            "date": r["tanggal_lengkap"],
            "imsak": r["imsak"],
            "fajr": r["subuh"],
            "syuruk": r["terbit"],
            "dhuha": r["dhuha"],
            "dhuhr": r["dzuhur"],
            "asr": r["ashar"],
            "maghrib": r["maghrib"],
            "isha": r["isya"],
        })

    # Validate
    for pt in prayer_times:
        times = [pt['imsak'], pt['fajr'], pt['syuruk'], pt['dhuha'], pt['dhuhr'], pt['asr'], pt['maghrib'], pt['isha']]
        for i in range(len(times) - 1):
            if times[i] >= times[i + 1]:
                print(f"  WARNING: {code} {pt['date']}: times not in order")
                break

    os.makedirs(out_dir, exist_ok=True)
    with open(out_path, 'w') as f:
        json.dump(prayer_times, f, indent=2)
        f.write('\n')

    return "written"


def main():
    if len(sys.argv) > 1:
        years = [int(sys.argv[1])]
    else:
        now = datetime.now()
        years = [now.year, now.year + 1]

    zones = parse_zones()
    print(f"Found {len(zones)} zones, fetching years: {[str(y) for y in years]}")

    # Build task list
    tasks = []
    for zone in zones:
        for year in years:
            for month in range(1, 13):
                tasks.append((zone, year, month))

    print(f"Total tasks: {len(tasks)}")

    total_written = 0
    total_skipped = 0
    total_empty = 0
    errors = []
    completed = 0

    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = {pool.submit(process_task, z, y, m): (z, y, m) for z, y, m in tasks}
        for future in as_completed(futures):
            completed += 1
            try:
                result = future.result()
            except Exception as e:
                zone, year, month = futures[future]
                errors.append(f"{zone['code']} {year}-{month:02d}: {e}")
                continue
            if result == "written":
                total_written += 1
            elif result == "skipped":
                total_skipped += 1
            elif result == "empty":
                total_empty += 1

            if completed % 500 == 0:
                print(f"  Progress: {completed}/{len(tasks)} ({total_written} written, {total_skipped} skipped, {total_empty} empty)")

    print(f"\nDone: {total_written} written, {total_skipped} skipped, {total_empty} empty, {len(errors)} failed")
    if errors:
        for e in errors[:20]:
            print(f"  FAILED {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()
