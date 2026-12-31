#!/usr/bin/env python3
"""
Widen Bario (Mufti Sarawak's zone 1) southwards to Pa Mada, Ramudu and Pa Dalih.

These Kelabit villages are 17-21 km from Bario town. The mufti's list only says
"Bario", and the poster's drawing stops short of them, so they were in zone 5
(Miri), whose Subuh there is 6-8 minutes late. Long Lellang and Long Banga,
further away, stay in zone 5.

Usage (needs shapely):
  python3 scripts/patch_my_bario.py data/geojson/MY-osm-geojson-20261230.json 20270101
"""

import json
import os
import sys

from shapely.geometry import MultiPoint, Point, mapping, shape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patch_my_sarawak import KM, ROOT, clean  # noqa: E402

BARIO = (3.748, 115.460)
VILLAGES = [(3.567, 115.555), (3.554, 115.495), (3.595, 115.528)]
STAY = [(3.421, 115.154), (3.203, 115.394)]  # Long Lellang, Long Banga
MARGIN_KM = 3


def main():
    base = json.load(open(sys.argv[1]))
    shapes = {f['properties']['shapeName']: shape(f['geometry']) for f in base['features']}
    south = MultiPoint([(lng, lat) for lat, lng in [BARIO, *VILLAGES]]).convex_hull.buffer(MARGIN_KM * KM)
    bario = shapes['Bario'].union(shapes['Miri'].intersection(south))
    miri = shapes['Miri'].difference(south)
    new = {'Bario': clean(bario), 'Miri': clean(miri)}
    for lat, lng in [BARIO, *VILLAGES]:
        assert new['Bario'].contains(Point(lng, lat)), (lat, lng)
    for lat, lng in STAY:
        assert not new['Bario'].contains(Point(lng, lat)), (lat, lng)
    features = [{**f, 'geometry': mapping(new[f['properties']['shapeName']])}
                if f['properties']['shapeName'] in new else f for f in base['features']]
    out = os.path.join(ROOT, 'data', 'geojson', f'MY-osm-geojson-{sys.argv[2]}.json')
    with open(out, 'w') as fh:
        json.dump({**base, 'features': features}, fh, separators=(',', ':'))
    print(f'wrote {out}: {len(features)} shapes; Bario {shapes["Bario"].area / KM**2:.0f} -> {new["Bario"].area / KM**2:.0f} km2')


if __name__ == '__main__':
    main()
