#!/usr/bin/env python3
"""
Verify prayer time data integrity.

Runs all checks and reports a summary:
- Zone code collisions across all countries
- Next month data availability
- Prayer time ordering (imsak < fajr < syuruk [< dhuha] < dhuhr < asr < maghrib < isha)
- Day count per month
- Calculation methods: data/methods.yaml is well formed (needs pyyaml)
- Location → zone: the points in tests/zone-points/<CC>.yaml must find their
  zone through the country's geojson and mapping, as the app does

Usage:
  python3 scripts/verify_data.py              # check all countries, current year
  python3 scripts/verify_data.py 2026         # check specific year
  python3 scripts/verify_data.py 2026 MY ID   # check specific year and countries
  python3 scripts/verify_data.py zones MY     # only the location → zone checks
  python3 scripts/verify_data.py methods      # only the calculation methods check

Exits with code 1 if any issues found.
"""

import glob
import json
import os
import re
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def discover_countries():
    """Find all country codes from zone files in data/zones/."""
    zones_dir = os.path.join(ROOT, "data", "zones")
    countries = {}
    for f in sorted(os.listdir(zones_dir)):
        if f.endswith('.yaml'):
            cc = f.replace('.yaml', '')
            countries[cc] = os.path.join("data", "zones", f)
    return countries


def parse_zone_codes(path):
    """Read zone codes from a zones YAML file."""
    zones = []
    with open(os.path.join(ROOT, path)) as f:
        for line in f:
            m = re.match(r'\s+- code:\s+(\S+)', line)
            if m:
                zones.append(m.group(1))
    return zones


def file_folders(path):
    """zone code, month -> the folder with its files (`files` in the zone), or
    None for a month before a zone that has no files of its own."""
    text = open(os.path.join(ROOT, path)).read()
    if '\n    files:' not in text:
        return lambda code, month: code
    import yaml
    from utils import file_zone
    zones = {z['code']: z for z in yaml.safe_load(text)['zones']}
    times = os.path.join(ROOT, 'data', 'prayer-times', os.path.basename(path)[:-5])

    def folder(code, month):
        found = file_zone(zones[code], month)
        if found == code and 'files' in zones[code] and month < str(zones[code]['files'][0]['from']) \
                and not os.path.isdir(os.path.join(times, code)):
            return None
        return found
    return folder


def check_collisions(country_files):
    """Check for zone code collisions across all countries."""
    all_codes = []
    for cc, zones_file in country_files.items():
        for code in parse_zone_codes(zones_file):
            all_codes.append((code, cc))

    seen = defaultdict(list)
    for code, cc in all_codes:
        seen[code].append(cc)

    collisions = {k: v for k, v in seen.items() if len(v) > 1}
    return len(all_codes), collisions


# Zones whose next month may be missing on purpose or for a known, tracked
# reason: reported as WARN, so the fetch jobs still save everything else.
# Remove an entry once it's resolved.
KNOWN_GAPS_NEXT_MONTH = {
    # Diyanet still serves only 2026 for Marmaraereglisi.
    "TR/TR9875": "Diyanet has no 2027 for Marmaraereglisi yet",
}


def check_next_month(country_files, countries_filter):
    """Check that next month's data exists for all zones."""
    today = datetime.now()
    next_month = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
    year = next_month.strftime('%Y')
    month = next_month.strftime('%m')

    ok = 0
    missing = []
    for cc, zones_file in country_files.items():
        if countries_filter and cc not in countries_filter:
            continue
        zones = parse_zone_codes(zones_file)
        folder = file_folders(zones_file)
        for zone in zones:
            source = folder(zone, f"{year}-{month}")
            if source is None:
                continue
            path = os.path.join(ROOT, "data", "prayer-times", cc, source, f"{year}-{month}.json")
            if os.path.exists(path):
                ok += 1
            else:
                missing.append(f"{cc}/{zone}/{year}-{month}")
    return year, month, ok, missing


def check_year_data(country_files, year, countries_filter):
    """Check all 12 months for a given year."""
    ok = 0
    missing = []
    for cc, zones_file in country_files.items():
        if countries_filter and cc not in countries_filter:
            continue
        zones = parse_zone_codes(zones_file)
        folder = file_folders(zones_file)
        for zone in zones:
            for m in range(1, 13):
                source = folder(zone, f"{year}-{m:02d}")
                if source is None:
                    continue
                path = os.path.join(ROOT, "data", "prayer-times", cc, source, f"{year}-{m:02d}.json")
                if os.path.exists(path):
                    ok += 1
                else:
                    missing.append(f"{cc}/{zone}/{year}-{m:02d}")
    return ok, missing


def check_prayer_order(countries_filter):
    """Validate prayer time ordering in all JSON files."""
    errors = []
    files_checked = 0
    prayer_dir = os.path.join(ROOT, "data", "prayer-times")

    for cc in sorted(os.listdir(prayer_dir)):
        if countries_filter and cc not in countries_filter:
            continue
        cc_dir = os.path.join(prayer_dir, cc)
        if not os.path.isdir(cc_dir):
            continue
        for zone in sorted(os.listdir(cc_dir)):
            zone_dir = os.path.join(cc_dir, zone)
            if not os.path.isdir(zone_dir):
                continue
            for f in sorted(os.listdir(zone_dir)):
                if not f.endswith('.json'):
                    continue
                path = os.path.join(zone_dir, f)
                with open(path) as fh:
                    data = json.load(fh)
                files_checked += 1
                for r in data:
                    keys = ['imsak', 'fajr', 'syuruk', 'dhuha', 'dhuhr', 'asr', 'maghrib', 'isha']
                    times = [r[k] for k in keys if k in r]
                    # imsak <= fajr is allowed (some authorities set them equal)
                    # all others must be strictly ascending
                    if times[0] > times[1]:
                        errors.append(f"{cc}/{zone}/{f} {r['date']}: imsak > fajr")
                        continue
                    for i in range(1, len(times) - 1):
                        if times[i] >= times[i + 1]:
                            errors.append(f"{cc}/{zone}/{f} {r['date']}: order error")
                            break
    return files_checked, errors


def check_day_counts(countries_filter):
    """Validate day counts per month, and that each row is in the file's month."""
    issues = []
    prayer_dir = os.path.join(ROOT, "data", "prayer-times")

    for cc in sorted(os.listdir(prayer_dir)):
        if countries_filter and cc not in countries_filter:
            continue
        cc_dir = os.path.join(prayer_dir, cc)
        if not os.path.isdir(cc_dir):
            continue
        for zone in sorted(os.listdir(cc_dir)):
            zone_dir = os.path.join(cc_dir, zone)
            if not os.path.isdir(zone_dir):
                continue
            for f in sorted(os.listdir(zone_dir)):
                if not f.endswith('.json'):
                    continue
                path = os.path.join(zone_dir, f)
                with open(path) as fh:
                    data = json.load(fh)
                year = int(f[:4])
                month = int(f[5:7])
                if month == 12:
                    expected = (date(year + 1, 1, 1) - date(year, month, 1)).days
                else:
                    expected = (date(year, month + 1, 1) - date(year, month, 1)).days
                if len(data) != expected:
                    issues.append(f"{cc}/{zone}/{f}: {len(data)} days, expected {expected}")
                # Every row must belong to the file's month (a fetcher once
                # filed a 2026 table as 2027).
                wrong = [r.get('date') for r in data if not str(r.get('date', '')).startswith(f[:7])]
                if wrong:
                    issues.append(f"{cc}/{zone}/{f}: {len(wrong)} rows from another month, e.g. {wrong[0]}")
    return issues


def country_map_files(cc, date=None):
    """The geojson and mapping files (in data/) and shape property that
    countries.yaml lists for a country, or None. With a date, the entry of
    the country's dated `maps` list that starts on that date."""
    text = open(os.path.join(ROOT, 'data', 'countries.yaml')).read()
    block = re.search(rf'- code: {cc}\n(.*?)(?=\n  - code:|\Z)', text, re.S)
    if not block:
        return None
    # Only the country's own fields (4 spaces), not those inside `maps`.
    fields = dict(re.findall(r'^ {4}(\w+): (.+)$', block.group(1), re.M))
    path = lambda url: os.path.join(ROOT, 'data', url.split('.app/', 1)[1])
    if date:
        entry = re.search(rf'- from: "{date}"\n\s+geojson: (\S+)\n\s+mapping: (\S+)', block.group(1))
        if not entry:
            return None
        return path(entry.group(1)), path(entry.group(2)), fields['shape_property']
    return path(fields['geojson']), path(fields['mapping']), fields['shape_property']


def _in_ring(x, y, ring):
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _in_polygon(x, y, rings):
    return _in_ring(x, y, rings[0]) and not any(_in_ring(x, y, h) for h in rings[1:])


def shapes_at(features, lat, lng):
    """Every feature containing the point (more than one means overlapping
    shapes, which the app may resolve either way)."""
    found = []
    for f in features:
        g = f.get('geometry')
        if not g:
            continue
        polys = [g['coordinates']] if g['type'] == 'Polygon' else g['coordinates']
        if any(_in_polygon(lng, lat, p) for p in polys):
            found.append(f)
    return found


# Like the app (lib/service/zone.ts): a point just outside every shape (a
# beach, a pier, a water village) takes the nearest shape within about 4 km.
NEARBY_STEPS_DEG = [0.01, 0.02, 0.04]
DIRECTIONS = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]


def nearby_shapes(features, lat, lng):
    for step in NEARBY_STEPS_DEG:
        for dlat, dlng in DIRECTIONS:
            found = shapes_at(features, lat + dlat * step, lng + dlng * step)
            if found:
                return found
    return []


def check_zone_points(countries_filter):
    """Look up each test point's zone. Returns (checked, failures, nearby):
    nearby lists the points found only by the app's nearby search."""
    checked, failures, nearby = 0, [], []
    for path in sorted(glob.glob(os.path.join(ROOT, 'tests', 'zone-points', '*.yaml'))):
        # MY.yaml tests the map apps use; MY@2027-01-01.yaml the dated map
        # from that date.
        cc, _, date = os.path.basename(path)[:-5].partition('@')
        if countries_filter and cc not in countries_filter:
            continue
        files = country_map_files(cc, date or None)
        if not files:
            failures.append(f"{cc}{'@' + date if date else ''}: not in countries.yaml")
            continue
        label = f"{cc}@{date}" if date else cc
        geojson_path, mapping_path, prop = files
        features = json.load(open(geojson_path))['features']
        mapping = json.load(open(mapping_path))
        for line in open(path):
            m = re.search(r'zone: (\w+), lat: ([-\d.]+), lng: ([-\d.]+), note: (.*?) \}', line)
            if not m:
                continue
            want, lat, lng, note = m.group(1), float(m.group(2)), float(m.group(3)), m.group(4)
            checked += 1
            found = shapes_at(features, lat, lng)
            if not found:
                found = nearby_shapes(features, lat, lng)
                if found:
                    nearby.append(f"{label} {note}")
            zones = sorted({mapping.get(f['properties'].get(prop), {}).get('zone', '?') for f in found})
            if len(found) > 1:
                names = ', '.join(f['properties'].get(prop, '?') for f in found)
                failures.append(f"{label} {note} ({lat}, {lng}): overlapping shapes {names}")
            elif zones != [want]:
                got = zones[0] if zones else 'no shape'
                failures.append(f"{label} {note} ({lat}, {lng}): want {want}, got {got}")
    return checked, failures, nearby


# Zones with no shape on purpose (never found by location; chosen by hand).
NO_SHAPE_OK = {
    'ID': {'PAP29': 'Kab. Yapen Waropen, split in 2002 into zones of their own'},
    'TR': {'TR9676': "Konya's city districts have their own zones"},
    'BA': {'BA104': 'Žepa, a village in Rogatica'},
    'OM': {'OM49': 'Seeq: same point as OM18 Aljabel Alakhdhar'},
    # SWK01-12: on the API's map; the apps' map has them as MFSWK01-12, codes
    # that are never reused. The other MF zones here were on the apps' map in
    # December 2026 only.
    'MY': {f'SWK{i:02d}': 'MFSWK on the apps\' map' for i in range(1, 13)}
          | {'MFSWK01B': 'joined to MFSWK01', 'MFSWK07B': 'joined to MFSWK07'}
          | {f'MFSGR{i:02d}': "JAKIM's SGR01-09 have its times" for i in range(1, 10)},
    # Awqaf areas with no published location (oil fields, a border-guard
    # post, small villages and valleys): places there take the nearest area.
    'AE': {z: 'location not published' for z in (
        'AE3', 'AE8', 'AE9', 'AE10', 'AE20', 'AE21', 'AE22', 'AE28', 'AE29', 'AE30',
        'AE37', 'AE47', 'AE49', 'AE54', 'AE55', 'AE56', 'AE57')},
}
NO_SHAPE_OK_STATES = {'BA': {'Sandžak'}}  # outside Bosnia's map
# Known gaps being fixed: reported, but don't fail the check yet.
KNOWN_GAPS = set()


def check_zone_structure(countries_filter):
    """Every map shape must have a zone, and every zone a shape (unless
    listed above). Returns (failures, warnings)."""
    failures, warnings = [], []
    for path in sorted(glob.glob(os.path.join(ROOT, 'data', 'zones', '*.yaml'))):
        cc = os.path.basename(path)[:-5]
        if countries_filter and cc not in countries_filter:
            continue
        files = country_map_files(cc)
        if not files:
            continue
        geojson_path, mapping_path, prop = files
        features = json.load(open(geojson_path))['features']
        mapping = json.load(open(mapping_path))
        problems = []
        for f in features:
            key = f['properties'].get(prop)
            if not f.get('geometry'):
                problems.append(f"{cc} shape {f['properties'].get('shapeName')} has no geometry")
            elif key not in mapping:
                problems.append(f"{cc} shape {f['properties'].get('shapeName')} ({key}) has no zone")
        mapped = {v['zone'] for v in mapping.values()}
        text = open(path).read()
        for code, state in re.findall(r'- code: (\S+)\n(?:    .+\n)*?    state: (.+)\n', text):
            if code in mapped or code in NO_SHAPE_OK.get(cc, {}) \
                    or state in NO_SHAPE_OK_STATES.get(cc, set()):
                continue
            problems.append(f"{cc} zone {code} has no shape (never found by location)")
        # A code of ours needs the authority's own zone name for the apps.
        for block in re.split(r'\n(?=  - code: )', text):
            code = re.match(r'\s*- code: (MF\S+)', block)
            if code and '\n    official:' not in block:
                problems.append(f"{cc} zone {code.group(1)} has no `official` label")
        if cc in KNOWN_GAPS:
            if problems:
                warnings.append(f"{cc}: {len(problems)} known gaps, e.g. {problems[0]}")
        else:
            failures += problems
    return failures, warnings


METHOD_KEYS = {'label', 'fajr_angle', 'isha_angle', 'isha_interval', 'maghrib_angle',
               'adjustments', 'rounding'}
ADJUSTMENT_KEYS = {'fajr', 'sunrise', 'dhuhr', 'asr', 'maghrib', 'isha'}


def check_methods():
    """Check data/methods.yaml. Returns a list of problems."""
    import yaml
    doc = yaml.safe_load(open(os.path.join(ROOT, 'data', 'methods.yaml')))
    methods = doc.get('methods') or {}
    problems = []
    if doc.get('default') not in methods:
        problems.append(f"default {doc.get('default')!r} is not a method")
    for name, m in methods.items():
        unknown = set(m) - METHOD_KEYS
        if unknown:
            problems.append(f"{name}: unknown keys {sorted(unknown)}")
        if not m.get('label'):
            problems.append(f"{name}: no label")
        if not isinstance(m.get('fajr_angle'), (int, float)):
            problems.append(f"{name}: fajr_angle missing")
        if ('isha_angle' in m) == ('isha_interval' in m):
            problems.append(f"{name}: needs exactly one of isha_angle, isha_interval")
        bad = set(m.get('adjustments') or {}) - ADJUSTMENT_KEYS
        if bad:
            problems.append(f"{name}: unknown adjustments {sorted(bad)}")
        if m.get('rounding', 'nearest') not in ('nearest', 'up'):
            problems.append(f"{name}: rounding must be nearest or up")
    for cc, name in (doc.get('countries') or {}).items():
        if not re.fullmatch(r'[A-Z]{2}', str(cc)):
            problems.append(f"country {cc!r} is not an ISO 3166-1 alpha-2 code")
        if name not in methods:
            problems.append(f"{cc}: method {name!r} doesn't exist")
    return problems


def report_methods(problems):
    if problems:
        print(f"FAIL  Calculation methods: {len(problems)} problems")
        for p in problems:
            print(f"        {p}")
        return True
    print("OK    Calculation methods")
    return False


def main():
    country_files = discover_countries()

    # Parse args
    year = str(datetime.now().year)
    countries_filter = set()
    for arg in sys.argv[1:]:
        if arg.isdigit() and len(arg) == 4:
            year = arg
        elif arg.upper() in country_files:
            countries_filter.add(arg.upper())

    has_issues = False

    if 'methods' in sys.argv[1:]:
        sys.exit(1 if report_methods(check_methods()) else 0)

    if 'zones' in sys.argv[1:]:
        structure, warnings = check_zone_structure(countries_filter)
        for w in warnings:
            print(f"WARN  {w}")
        if structure:
            print(f"FAIL  Shapes ↔ zones: {len(structure)} problems")
            for f in structure:
                print(f"        {f}")
        else:
            print("OK    Shapes ↔ zones: every shape has a zone, every zone a shape")
        checked, failures, nearby = check_zone_points(countries_filter)
        report_zone_points(checked, failures, nearby)
        sys.exit(1 if failures or structure else 0)

    # 1. Zone collisions
    total_zones, collisions = check_collisions(country_files)
    if collisions:
        print(f"FAIL  Zone collisions: {len(collisions)}")
        for code, ccs in sorted(collisions.items()):
            print(f"        {code}: {', '.join(ccs)}")
        has_issues = True
    else:
        print(f"OK    Zone collisions: none ({total_zones} zones)")

    # 2. Next month
    nm_year, nm_month, nm_ok, nm_missing = check_next_month(country_files, countries_filter)
    known = [m for m in nm_missing if m.rsplit("/", 1)[0] in KNOWN_GAPS_NEXT_MONTH]
    nm_missing = [m for m in nm_missing if m not in known]
    for m in known:
        print(f"WARN  Next month: {m} missing ({KNOWN_GAPS_NEXT_MONTH[m.rsplit('/', 1)[0]]})")
    if nm_missing:
        print(f"FAIL  Next month ({nm_year}-{nm_month}): {len(nm_missing)} zones missing")
        for m in nm_missing[:5]:
            print(f"        {m}")
        if len(nm_missing) > 5:
            print(f"        ... and {len(nm_missing) - 5} more")
        has_issues = True
    else:
        print(f"OK    Next month ({nm_year}-{nm_month}): {nm_ok} zones complete")

    # 3. Year completeness
    yr_ok, yr_missing = check_year_data(country_files, year, countries_filter)
    if yr_missing:
        # Group by country
        by_cc = defaultdict(int)
        for m in yr_missing:
            by_cc[m.split('/')[0]] += 1
        summary = ", ".join(f"{cc}: {n}" for cc, n in sorted(by_cc.items()))
        print(f"WARN  Year {year}: {len(yr_missing)} files missing ({summary})")
    else:
        print(f"OK    Year {year}: {yr_ok} files complete")

    # 4. Prayer time ordering
    files_checked, order_errors = check_prayer_order(countries_filter)
    if order_errors:
        print(f"FAIL  Prayer order: {len(order_errors)} errors in {files_checked} files")
        for e in order_errors[:5]:
            print(f"        {e}")
        if len(order_errors) > 5:
            print(f"        ... and {len(order_errors) - 5} more")
        has_issues = True
    else:
        print(f"OK    Prayer order: {files_checked} files checked")

    # 5. Day counts
    day_issues = check_day_counts(countries_filter)
    wrong_month = [d for d in day_issues if "from another month" in d]
    partial = [d for d in day_issues if d not in wrong_month]
    if wrong_month:
        print(f"FAIL  Dates: {len(wrong_month)} files hold rows from another month")
        for d in wrong_month[:5]:
            print(f"        {d}")
        has_issues = True
    if partial:
        print(f"WARN  Day counts: {len(partial)} partial months")
        for d in partial[:5]:
            print(f"        {d}")
        if len(partial) > 5:
            print(f"        ... and {len(partial) - 5} more")
    if not day_issues:
        print(f"OK    Day counts: all correct")

    # 6. Calculation methods (skipped without pyyaml)
    try:
        if report_methods(check_methods()):
            has_issues = True
    except ImportError:
        print("SKIP  Calculation methods: pyyaml not installed")

    # 7. Location → zone
    checked, failures, nearby = check_zone_points(countries_filter)
    if report_zone_points(checked, failures, nearby):
        has_issues = True

    if has_issues:
        sys.exit(1)


def report_zone_points(checked, failures, nearby):
    if nearby:
        print(f"      Found by the nearby search (outside every shape): {', '.join(nearby)}")
    if failures:
        print(f"FAIL  Location → zone: {len(failures)} of {checked} points wrong")
        for f in failures:
            print(f"        {f}")
        return True
    print(f"OK    Location → zone: {checked} points")
    return False


if __name__ == '__main__':
    main()
