#!/usr/bin/env python3
"""
Write data/version.json: a fingerprint of the published data, so a server
that caches it (simplesolat-api) can tell when to reload.

  {"lists": "<hash>", "times": "<hash>"}

- lists: countries, zones, areas, methods, maps and mappings
- times: every zone's and area's month files

A fingerprint changes only when the content does. Generated at deploy time,
not committed. Run it after build_areas.py and before build_country_files.py
(the whole-country files repeat the zones' files).

Usage:
  python3 scripts/build_version.py
"""

import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')


def files(*names):
    """The files under these names in data/, as sorted relative paths."""
    found = []
    for name in names:
        path = os.path.join(DATA, name)
        if os.path.isfile(path):
            found.append(name)
        for folder, _, children in os.walk(path):
            found += [os.path.relpath(os.path.join(folder, c), DATA) for c in children]
    return sorted(found)


def fingerprint(paths):
    digest = hashlib.sha256()
    for path in paths:
        with open(os.path.join(DATA, path), 'rb') as f:
            digest.update(f'{path}\n{hashlib.sha256(f.read()).hexdigest()}\n'.encode())
    return digest.hexdigest()[:16]


def is_zone_month(path):
    # prayer-times/<CC>/<ZONE>/<YYYY-MM>.json, not a leftover country file.
    return path.count(os.sep) == 3


def main():
    version = {
        'lists': fingerprint(files('countries.yaml', 'methods.yaml', 'zones', 'areas', 'geojson', 'mappings')),
        'times': fingerprint(filter(is_zone_month, files('prayer-times'))),
    }
    with open(os.path.join(DATA, 'version.json'), 'w') as f:
        json.dump(version, f)
        f.write('\n')
    print(f'version: {version}')


if __name__ == '__main__':
    main()
