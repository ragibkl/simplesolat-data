#!/usr/bin/env python3
"""
Add Sarawak's 2027 zones to Malaysia's zone map.

From 1 January 2027 Jabatan Mufti Sarawak has 12 zones instead of 9. Most
follow whole districts; this cuts out the places that don't, as shapes of
their own, from the zone map on the mufti's poster (058/2026, traced into
sources/muftisarawak/poster-zones.geojson; typically within 1 km, up to about
5 km inland):
- Bario and Ba'kelalan (zone 1): a small highland area. The rest of Bario
  sub-district (OSM: part of Miri) is zone 5, the rest of Lawas zone 3.
- Merapok (zone 2): the north-east corner of Lawas, wider than JAKIM's Zon
  Khas around Kampung Patarikan, which stays a shape of its own.
- Long Busang (zone 4): the east of Bukit Mabong; the rest is zone 7.
- Maludam (zone 11): the peninsula in Pusa; the rest is zone 10.
- Igan (zone 8; the rest of Matu is zone 9): the poster has it right on the
  border, so a small circle around the town.

Usage (needs shapely):
  python3 scripts/patch_my_sarawak.py data/geojson/MY-osm-geojson-20261109.json <YYYYMMDD>
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patch_my_zones import ROOT, circle, parts  # noqa: E402
from shapely.geometry import Point, mapping, shape  # noqa: E402

POSTER = os.path.join(ROOT, 'sources', 'muftisarawak', 'poster-zones.geojson')
KM = 1 / 111.32


def rounded(obj):
    if isinstance(obj, float):
        return round(obj, 5)
    if isinstance(obj, (list, tuple)):
        return [rounded(x) for x in obj]
    return obj


def main():
    base = json.load(open(sys.argv[1]))
    shapes = {f['properties']['shapeName']: shape(f['geometry']) for f in base['features']}
    poster = {f['properties']['zone']: shape(f['geometry'])
              for f in json.load(open(POSTER))['features']}

    def with_point(geom, lat, lng):
        """The part of the shape with this place in it."""
        return next(p for p in parts(geom) if p.contains(Point(lng, lat)))

    # Zone 1 and 2 are small: widened a little, so the places on their edge
    # (Bario town is on zone 1's) are safely inside.
    zone1 = poster[1].buffer(3 * KM)
    # The big zones' borders: what's left of the district outside the
    # neighbouring zone.
    new = {
        'Bario': with_point(shapes['Miri'].intersection(zone1), 3.748, 115.460),
        "Ba'kelalan": with_point(shapes['Lawas'].intersection(zone1), 3.978, 115.620),
        'Merapok': shapes['Lawas'].intersection(poster[2].buffer(2 * KM)),
        'Long Busang': with_point(shapes['Bukit Mabong'].difference(poster[7]).buffer(-KM / 2).buffer(KM / 2)
                                  .intersection(shapes['Bukit Mabong']), 1.872, 114.314),
        'Maludam': with_point(shapes['Pusa'].difference(poster[10].buffer(KM / 2)), 1.660, 111.037),
        'Igan': circle(2.821, 111.706, 5.0).intersection(shapes['Matu']),
    }
    sources = {'Bario': ['Miri'], "Ba'kelalan": ['Lawas'], 'Merapok': ['Lawas'],
               'Long Busang': ['Bukit Mabong'], 'Maludam': ['Pusa'], 'Igan': ['Matu']}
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
