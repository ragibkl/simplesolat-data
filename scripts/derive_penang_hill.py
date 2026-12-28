#!/usr/bin/env python3
"""
Times for the top of Penang Hill (zone MFPNG02): PNG01's, with Syuruk 4
minutes earlier and Maghrib 4 minutes later.

The rule is Mufti Pulau Pinang's, printed on each month of its 1448H calendar:
"Bagi Kawasan Puncak Bukit Bendera (813 m): Waktu Syuruk - Kurang 4 Minit,
Waktu Maghrib - Tambah 4 Minit"
(https://mufti.penang.gov.my/images/Articles/Takwim_2026_2027_1448H.pdf).
Nothing else is adjusted, so the other times stay PNG01's, Dhuha included.

Run it whenever PNG01 changes (fetch_jakim.yml does).

Usage:
  python3 scripts/derive_penang_hill.py           # write
  python3 scripts/derive_penang_hill.py --check   # fail if out of date
"""

import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIMES = os.path.join(ROOT, 'data', 'prayer-times', 'MY')
SHIFT = {'syuruk': -4, 'maghrib': 4}


def shifted(time, minutes):
    total = int(time[:2]) * 60 + int(time[3:]) + minutes
    return f'{total // 60:02d}:{total % 60:02d}'


def main():
    check = '--check' in sys.argv[1:]
    stale = []
    os.makedirs(os.path.join(TIMES, 'MFPNG02'), exist_ok=True)
    for path in sorted(glob.glob(os.path.join(TIMES, 'PNG01', '*.json'))):
        days = json.load(open(path))
        for day in days:
            for key, minutes in SHIFT.items():
                day[key] = shifted(day[key], minutes)
        text = json.dumps(days, indent=2)
        out = os.path.join(TIMES, 'MFPNG02', os.path.basename(path))
        if os.path.exists(out) and open(out).read().rstrip('\n') == text:
            continue
        stale.append(os.path.basename(path))
        if not check:
            with open(out, 'w') as f:
                f.write(text + ('\n' if open(path).read().endswith('\n') else ''))
    print(f"MFPNG02: {len(stale)} months {'out of date' if check else 'written'}")
    if check and stale:
        sys.exit('Run python3 scripts/derive_penang_hill.py')


if __name__ == '__main__':
    main()
