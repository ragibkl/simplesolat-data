#!/usr/bin/env python3
"""
Add the top of Penang Hill (Bukit Bendera) to Malaysia's zone map.

Mufti Pulau Pinang's calendar adjusts Syuruk and Maghrib for "Kawasan Puncak
Bukit Bendera (813 m)" but gives no border. This circle is our estimate: the
ridge from the upper station past The Habitat to Western Hill and Tiger Hill,
with the buildings above 500 m (where the mufti's general rule for high places
gives 3 minutes or more), and not the middle or lower station. Better a bit big
than small: in the lower parts Maghrib is a little late, never early. The 500 m
contour itself was considered: it runs on for kilometres of forest, and leaves
out the houses at 400-500 m, who'd then break their fast early.

Usage (needs shapely):
  python3 scripts/patch_my_penang_hill.py data/geojson/MY-osm-geojson-20261229.json 20261230
"""

import json
import os
import sys

from shapely.geometry import mapping, shape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patch_my_sarawak import clean  # noqa: E402
from patch_my_zones import circle  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = 'Zon Khas Bukit Bendera'
LAT, LNG, RADIUS_KM = 5.4235, 100.2600, 1.7
DISTRICTS = ['Timur Laut', 'Barat Daya']


def main():
    base = json.load(open(sys.argv[1]))
    hill = circle(LAT, LNG, RADIUS_KM)
    features, cut = [], set()
    for f in base['features']:
        name = f['properties']['shapeName']
        assert name != NAME, f'{NAME} is already on this map'
        geom = shape(f['geometry'])
        if geom.intersects(hill):
            assert name in DISTRICTS, name
            cut.add(name)
            f = {**f, 'geometry': mapping(clean(geom.difference(hill)))}
        features.append(f)
    assert cut == set(DISTRICTS), cut
    features.append({
        'type': 'Feature',
        'properties': {'shapeName': NAME, 'shapeGroup': 'MYS', 'shapeType': 'ZONE'},
        'geometry': mapping(clean(hill)),
    })
    out = os.path.join(ROOT, 'data', 'geojson', f'MY-osm-geojson-{sys.argv[2]}.json')
    with open(out, 'w') as fh:
        json.dump({**base, 'features': features}, fh, separators=(',', ':'))
    print(f'wrote {out}: {len(features)} shapes')


if __name__ == '__main__':
    main()
