#!/usr/bin/env python3
"""
Check the area table (data/areas/<CC>.yaml).

  python3 scripts/check_areas.py              # check the table
  python3 scripts/check_areas.py --base REF   # also compare with a git ref

The table:
- IDs are well formed and unique, and every shape on the apps' map has
  exactly one area
- every zone named exists, and has no gaps between months
- every area has, on every published day, exactly the times the apps show
  there now (through countries.yaml's mapping), apart from Dhuha where the
  apps show another authority's (listed). Until the apps use the areas.

With --base (pull requests):
- no ID that exists there has disappeared or moved to another shape
- lists the areas whose times change: from when, and by how many minutes
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter

from build_areas import ROOT, Zones, area_months, load_areas
from verify_data import country_map_files, parse_zone_codes

PRAYERS = ['imsak', 'fajr', 'syuruk', 'dhuha', 'dhuhr', 'asr', 'maghrib', 'isha']


def without_dhuha(entries):
    return [{k: v for k, v in e.items() if k != 'dhuha'} for e in entries]


def check_table(cc, areas):
    problems = []
    for key in ('id', 'shape'):
        for value, n in Counter(a[key] for a in areas).items():
            if n > 1:
                problems.append(f'{key} {value} is listed {n} times')
    for a in areas:
        if not re.fullmatch(rf'{cc}-[A-Z]{{3}}(-[A-Z0-9]+)+', a['id']):
            problems.append(f"{a['id']}: not a valid ID")
        for key in ('name', 'state'):
            if not a.get(key):
                problems.append(f"{a['id']}: no {key}")
        for start, _ in a['zones']:
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', start):
                problems.append(f"{a['id']}: {start} is not a date")

    geojson_path, mapping_path, prop = country_map_files(cc)
    shapes = {f['properties'][prop] for f in json.load(open(geojson_path))['features']}
    listed = {a['shape'] for a in areas}
    problems += [f'shape {s} has no area' for s in sorted(shapes - listed)]
    problems += [f"area shape {s} isn't on the map" for s in sorted(listed - shapes)]

    known = set(parse_zone_codes(f'data/zones/{cc}.yaml'))
    mapping = json.load(open(mapping_path))
    zones = Zones(cc)
    days = 0
    own_dhuha = set()
    for a in areas:
        unknown = [z for _, z in a['zones'] if z not in known]
        if unknown:
            problems.append(f"{a['id']}: unknown zones {', '.join(unknown)}")
        if a['shape'] not in mapping:
            continue
        now = mapping[a['shape']]['zone']
        built = area_months(a, zones)
        for month in sorted(zones.months(now) | set(built)):
            want, got = zones.read(now, month), built.get(month)
            if want and got and want != got and without_dhuha(want) == without_dhuha(got) \
                    and any(z != now for _, z in a['zones']):
                own_dhuha.add(a['id'])
            elif want != got:
                what = 'missing' if got is None else 'new' if want is None else 'different'
                problems.append(f"{a['id']} {month}: {what}, the apps show {now}")
            days += len(want or [])
    if own_dhuha:
        print(f'      {cc}: Dhuha is the authority\'s own, not what the apps show, in {len(own_dhuha)} areas')
    return problems, days


def minutes(t):
    return int(t[:2]) * 60 + int(t[3:5])


def describe_changes(old, new):
    """What changes between two {month: entries}, or None."""
    a = {e['date']: e for es in old.values() for e in es}
    b = {e['date']: e for es in new.values() for e in es}
    changed, gained, lost = [], sorted(set(b) - set(a)), sorted(set(a) - set(b))
    shift = {}
    for date in sorted(set(a) & set(b)):
        for p in PRAYERS:
            x, y = a[date].get(p), b[date].get(p)
            if x == y:
                continue
            changed.append(date)
            if x and y:
                d = minutes(y) - minutes(x)
                lo, hi = shift.get(p, (d, d))
                shift[p] = min(lo, d), max(hi, d)
            else:
                shift[p] = 'removed' if x else 'added'
                if y is None:
                    shift[p] = 'removed'
    if not (changed or gained or lost):
        return None
    parts = []
    if changed:
        dates = sorted(set(changed))
        text = ', '.join(
            f'{p} {v}' if isinstance(v, str)
            else f'{p} {v[0]:+d}' if v[0] == v[1] else f'{p} {v[0]:+d} to {v[1]:+d}'
            for p, v in shift.items())
        parts.append(f'{len(dates)} days from {dates[0]} to {dates[-1]}: {text} (minutes)')
    if gained:
        parts.append(f'{len(gained)} new days from {gained[0]}')
    if lost:
        parts.append(f'{len(lost)} days gone from {lost[0]}')
    return '; '.join(parts)


def compare(ref):
    """(problems, report lines) against a git ref."""
    problems, report = [], []
    with tempfile.TemporaryDirectory() as tmp:
        tree = os.path.join(tmp, 'base')
        subprocess.run(['git', 'worktree', 'add', '-q', '--detach', tree, ref], cwd=ROOT, check=True)
        try:
            before = load_areas(tree)
            after = load_areas()
            for cc, old_areas in before.items():
                new_areas = {a['id']: a for a in after.get(cc, [])}
                old_zones, new_zones = Zones(cc, tree), Zones(cc)
                old_ids = {a['id'] for a in old_areas}
                for old in old_areas:
                    new = new_areas.get(old['id'])
                    if not new:
                        problems.append(f"{old['id']} is gone: an ID is permanent")
                        continue
                    if new['shape'] != old['shape']:
                        problems.append(f"{old['id']} moved from shape {old['shape']} to {new['shape']}")
                    text = describe_changes(area_months(old, old_zones), area_months(new, new_zones))
                    if text:
                        report.append(f"- **{old['id']}**: {text}")
                report += [f'- **{i}**: new area' for i in new_areas if i not in old_ids]
            report += [f'- {cc}: new table, {len(a)} areas' for cc, a in after.items() if cc not in before]
        finally:
            subprocess.run(['git', 'worktree', 'remove', '--force', tree], cwd=ROOT, check=True)
    return problems, report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', help='git ref to compare with')
    args = parser.parse_args()

    failed = False
    for cc, areas in load_areas().items():
        problems, days = check_table(cc, areas)
        if problems:
            failed = True
            print(f'FAIL  {cc} areas: {len(problems)} problems')
            for p in problems:
                print(f'        {p}')
        else:
            print(f'OK    {cc} areas: {len(areas)}, same times as the apps on {days} area-days')

    if args.base:
        problems, report = compare(args.base)
        if problems:
            failed = True
            print(f'FAIL  Area IDs: {len(problems)} problems')
            for p in problems:
                print(f'        {p}')
        text = '\n'.join(['### Areas whose times change', ''] + (report or ['None.'])) + '\n'
        print(text)
        if os.environ.get('GITHUB_STEP_SUMMARY'):
            with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as f:
                f.write(text)
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
