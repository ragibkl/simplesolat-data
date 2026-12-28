#!/usr/bin/env python3
"""
Build each area's month files from the area table and the zones' files:

  data/areas/<CC>.yaml + data/prayer-times/<CC>/<ZONE>/<YYYY-MM>.json
    ->  data/prayer-times/<CC>/<AREA ID>/<YYYY-MM>.json

An area's file has the same format as a zone's, with each day taken from the
zone the table names for that date. A month is written only when every one of
its days has a source. Where a zone's files have another authority's Dhuha,
`area_dhuha_after_syuruk` in data/zones/<CC>.yaml gives its own, in minutes: an
area's times are all from the authority it names.

Generated at deploy time, not committed: the zones' files are the source, so
the two can't drift. Run it before build_country_files.py (which leaves the
areas out until the apps use them).

Usage:
  python3 scripts/build_areas.py
"""

import json
import os
import re
import shutil

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MONTH = re.compile(r'^(\d{4}-\d{2})\.json$')


def load_areas(root=ROOT):
    """{country: [area, ...]} from data/areas/*.yaml. An area's `zones` is a
    list of (from date, zone), oldest first."""
    folder = os.path.join(root, 'data', 'areas')
    result = {}
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        with open(os.path.join(folder, name)) as f:
            areas = yaml.safe_load(f)['areas']
        for area in areas:
            area['zones'] = sorted((str(d), z) for d, z in area['zones'].items())
        result[name[:-len('.yaml')]] = areas
    return result


class Zones:
    """Reads a country's zone month files, each once."""

    def __init__(self, cc, root=ROOT):
        self.dir = os.path.join(root, 'data', 'prayer-times', cc)
        self.cache = {}
        with open(os.path.join(root, 'data', 'zones', f'{cc}.yaml')) as f:
            self.own_dhuha = {z['code']: z['area_dhuha_after_syuruk'] for z in yaml.safe_load(f)['zones']
                              if 'area_dhuha_after_syuruk' in z}

    def months(self, zone):
        folder = os.path.join(self.dir, zone)
        if not os.path.isdir(folder):
            return set()
        return {m.group(1) for m in map(MONTH.match, os.listdir(folder)) if m}

    def read(self, zone, month):
        key = zone, month
        if key not in self.cache:
            path = os.path.join(self.dir, zone, f'{month}.json')
            self.cache[key] = json.load(open(path)) if os.path.exists(path) else None
        return self.cache[key]


def with_own_dhuha(entry, minutes):
    if minutes is None:
        return entry
    h, m = map(int, entry['syuruk'].split(':'))
    total = h * 60 + m + minutes
    return {**entry, 'dhuha': f'{total // 60:02d}:{total % 60:02d}'}


def area_months(area, zones):
    """{month: entries} for an area."""
    sources = area['zones']
    result = {}
    for month in sorted(set().union(*(zones.months(z) for _, z in sources))):
        # The zones in force on some day of the month, each with its first
        # and last date ('~' sorts after every date).
        entries, complete = [], True
        for i, (start, zone) in enumerate(sources):
            end = sources[i + 1][0] if i + 1 < len(sources) else '~'
            if start > f'{month}-31' or end <= f'{month}-01':
                continue
            data = zones.read(zone, month)
            if data is None:
                complete = False
                break
            entries += [with_own_dhuha(e, zones.own_dhuha.get(zone))
                        for e in data if start <= e['date'] < end]
        if complete and entries:
            result[month] = entries
    return result


def main():
    for cc, areas in load_areas().items():
        zones = Zones(cc)
        country_dir = os.path.join(ROOT, 'data', 'prayer-times', cc)
        for name in os.listdir(country_dir):
            if name.startswith(f'{cc}-'):
                shutil.rmtree(os.path.join(country_dir, name))
        files = 0
        for area in areas:
            folder = os.path.join(country_dir, area['id'])
            os.makedirs(folder)
            for month, entries in area_months(area, zones).items():
                with open(os.path.join(folder, f'{month}.json'), 'w') as f:
                    json.dump(entries, f, indent=2, ensure_ascii=False)
                    f.write('\n')
                files += 1
        print(f'{cc}: {len(areas)} areas, {files} month files')


if __name__ == '__main__':
    main()
