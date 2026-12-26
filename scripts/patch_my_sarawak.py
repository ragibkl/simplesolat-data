#!/usr/bin/env python3
"""
Add Sarawak's 2027 zones to Malaysia's zone map.

From 1 January 2027 Jabatan Mufti Sarawak has 12 zones instead of 9. The
official definition is a list of places per zone; the only map is the drawing
on the mufti's poster (058/2026). It is simplified (its town dots are 3 km off
on average), so zones follow administrative borders wherever they can and the
poster only decides where there is no such border:
- Bario and Ba'kelalan (zone 1), from the poster: a small highland area. The
  rest of Bario sub-district (OSM: part of Miri) is zone 5, the rest of Lawas
  zone 3.
- Merapok (zone 2), from the poster: the north-east corner of Lawas, no
  further west than JAKIM's Zon Khas around Kampung Patarikan (the mufti's
  reference point, the zone's westernmost), which stays a shape of its own.
- Long Busang (zone 4), from the poster: the east of Bukit Mabong; the rest is
  zone 7.
- Maludam (zone 11): the sub-district; the rest of Pusa is zone 10. OSM's is
  smaller than the gazette's (502 and 585 km2, Administrative Areas Order
  2016), which starts at the mouth of Batang Saribas; that corner is from the
  poster.
- Ulu Sebuyau (zone 11): Pantu district got it from Simunjan in 2021; the
  poster has it in zone 11 still. Added to Sebuyau.
- Kota Padawan (zone 12): on the line between Kuching and Samarahan districts,
  its town centre just inside Samarahan (zone 11). "Padawan" is in the list for
  zone 12: a small circle.
- Igan (zone 8; the rest of Matu is zone 9): a small circle around the town,
  which the poster has right on the border, and the coast from there to Dalat.

Usage (needs shapely):
  python3 scripts/patch_my_sarawak.py data/geojson/MY-osm-geojson-20261109.json <YYYYMMDD>
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patch_my_zones import ROOT, circle, parts  # noqa: E402
from shapely.affinity import translate  # noqa: E402
from shapely.geometry import MultiPolygon, Point, box, mapping, shape  # noqa: E402
from shapely.ops import unary_union  # noqa: E402
from shapely.validation import make_valid  # noqa: E402

POSTER = os.path.join(ROOT, 'sources', 'muftisarawak', 'poster-zones.geojson')
ADMIN = os.path.join(ROOT, 'sources', 'muftisarawak', 'admin-areas.geojson')
KM = 1 / 111.32


def rounded(obj):
    if isinstance(obj, dict):
        return {k: rounded(v) for k, v in obj.items()}
    if isinstance(obj, float):
        return round(obj, 5)
    if isinstance(obj, (list, tuple)):
        return [rounded(x) for x in obj]
    return obj


def clean(geom):
    """Rounded like the output, valid, without slivers."""
    geom = make_valid(shape(rounded(mapping(geom))))
    keep = [p for g in getattr(geom, 'geoms', [geom]) for p in parts(g)
            if p.geom_type == 'Polygon' and p.area > 0.01 * KM ** 2]
    return keep[0] if len(keep) == 1 else MultiPolygon(keep)


def main():
    base = json.load(open(sys.argv[1]))
    shapes = {f['properties']['shapeName']: shape(f['geometry']) for f in base['features']}
    poster = {f['properties']['zone']: shape(f['geometry'])
              for f in json.load(open(POSTER))['features']}

    def with_point(geom, lat, lng):
        """The part of the shape with this place in it."""
        return next(p for p in parts(geom) if p.contains(Point(lng, lat)))

    admin = {f['properties']['name']: shape(f['geometry'])
             for f in json.load(open(ADMIN))['features']}
    # Zone 1 is small: widened a little, so Bario town, on its edge, is safely
    # inside.
    zone1 = poster[1].buffer(3 * KM)
    # Zone 2 from the Zon Khas's west edge, and up to the coast.
    west = shapes['Zon Khas Kampung Patarikan'].bounds[0]
    zone2 = unary_union([translate(poster[2], 0, k * KM) for k in range(16)]
                        ).intersection(box(west, 4.8, 116, 5.2))
    # The big zones' borders: what's left of the district outside the
    # neighbouring zone.
    new = {
        'Bario': with_point(shapes['Miri'].intersection(zone1), 3.748, 115.460),
        "Ba'kelalan": with_point(shapes['Lawas'].intersection(zone1), 3.978, 115.620),
        'Merapok': shapes['Lawas'].intersection(zone2),
        'Long Busang': with_point(shapes['Bukit Mabong'].difference(poster[7]).buffer(-KM / 2).buffer(KM / 2)
                                  .intersection(shapes['Bukit Mabong']), 1.872, 114.314),
        'Maludam': shapes['Pusa'].intersection(admin['Maludam']).union(
            with_point(shapes['Pusa'].difference(poster[10].buffer(KM / 2)), 1.660, 111.037)),
        'Kota Padawan': circle(1.4277, 110.3256, 1.0).intersection(shapes['Samarahan']),
        'Igan': circle(2.821, 111.706, 5.0).union(box(111.706, 2.776, 112, 3)).intersection(shapes['Matu']),
    }
    sources = {'Bario': ['Miri'], "Ba'kelalan": ['Lawas'], 'Merapok': ['Lawas'],
               'Long Busang': ['Bukit Mabong'], 'Maludam': ['Pusa'], 'Igan': ['Matu'], 'Kota Padawan': ['Samarahan']}
    for name, districts in sources.items():
        assert not new[name].is_empty and name not in shapes, name
        for d in districts:
            shapes[d] = shapes[d].difference(new[name])

    shapes['Pantu'] = shapes['Pantu'].difference(admin['Ulu Sebuyau'])
    shapes['Sebuyau'] = shapes['Sebuyau'].union(admin['Ulu Sebuyau'].buffer(KM / 100))
    shapes['Sebuyau'] = shapes['Sebuyau'].difference(shapes['Pantu'])

    changed = {d for ds in sources.values() for d in ds} | {'Pantu', 'Sebuyau'}
    features = []
    for f in base['features']:
        n = f['properties']['shapeName']
        if n in changed:
            f = {**f, 'geometry': mapping(clean(shapes[n]))}
        features.append(f)
    for name, geom in new.items():
        features.append({
            'type': 'Feature',
            'properties': {'shapeName': name, 'shapeGroup': 'MYS', 'shapeType': 'ZONE'},
            'geometry': mapping(clean(geom)),
        })
    out = os.path.join(ROOT, 'data', 'geojson', f'MY-osm-geojson-{sys.argv[2]}.json')
    with open(out, 'w') as fh:
        json.dump({**base, 'features': features}, fh, separators=(',', ':'))
    print(f'wrote {out}: {len(features)} shapes')


if __name__ == '__main__':
    main()
