#!/usr/bin/env python3
"""
Add Sarawak's 2027 zones to Malaysia's zone map.

From 1 January 2027 Jabatan Mufti Sarawak has 12 zones instead of 9. Most
follow whole districts; this cuts out the places that don't, as shapes of
their own:
- Bario (zone 1): Bario sub-district, already a separate part of OSM's Miri.
- Ba'kelalan (zone 1; the rest of Lawas is zone 3): circle around the village
  group. No official boundary is published.
- Long Busang (zone 4; the rest of Bukit Mabong is zone 7): circle around the
  settlement. No official boundary is published.
- Igan (zone 8; the rest of Matu is zone 9) and Maludam (zone 11; the rest of
  Pusa is zone 10): named in those zones by the mufti, and by JAKIM before.

Zone list: https://muftinegeri.sarawak.gov.my/web/subpage/webpage_view/206

Usage (needs shapely):
  python3 scripts/patch_my_sarawak.py data/geojson/MY-osm-geojson-20261109.json <YYYYMMDD>
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patch_my_zones import ROOT, circle, parts  # noqa: E402
from shapely.geometry import mapping, shape  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

# (shape name, lat, lng, radius km, districts it is cut from)
CIRCLES = [
    ("Ba'kelalan", 3.9776, 115.6195, 12.0, ['Lawas']),
    ('Long Busang', 1.8720, 114.3140, 12.0, ['Bukit Mabong']),
    ('Igan', 2.8210, 111.7060, 5.0, ['Matu']),
    ('Maludam', 1.6600, 111.0370, 8.0, ['Pusa']),
]


def rounded(obj):
    if isinstance(obj, float):
        return round(obj, 5)
    if isinstance(obj, (list, tuple)):
        return [rounded(x) for x in obj]
    return obj


def main():
    base = json.load(open(sys.argv[1]))
    shapes = {f['properties']['shapeName']: shape(f['geometry']) for f in base['features']}
    new = {'Bario': unary_union([p for p in parts(shapes['Miri']) if p.centroid.x > 115])}
    sources = {'Bario': ['Miri']}
    for name, lat, lng, km, districts in CIRCLES:
        area = unary_union([shapes[d] for d in districts])
        new[name] = circle(lat, lng, km).intersection(area)
        sources[name] = districts
    for name, districts in sources.items():
        assert not new[name].is_empty and name not in shapes, name
        for d in districts:
            shapes[d] = shapes[d].difference(new[name])

    changed = {d for ds in sources.values() for d in ds}
    features = []
    for f in base['features']:
        n = f['properties']['shapeName']
        if n in changed:
            m = mapping(shapes[n])
            f = {**f, 'geometry': {**m, 'coordinates': rounded(m['coordinates'])}}
        features.append(f)
    for name, geom in new.items():
        m = mapping(geom)
        features.append({
            'type': 'Feature',
            'properties': {'shapeName': name, 'shapeGroup': 'MYS', 'shapeType': 'ZONE'},
            'geometry': {**m, 'coordinates': rounded(m['coordinates'])},
        })
    out = os.path.join(ROOT, 'data', 'geojson', f'MY-osm-geojson-{sys.argv[2]}.json')
    with open(out, 'w') as fh:
        json.dump({**base, 'features': features}, fh, separators=(',', ':'))
    print(f'wrote {out}: {len(features)} shapes')


if __name__ == '__main__':
    main()
