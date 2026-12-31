#!/usr/bin/env python3
"""
Check JAKIM's times for Sarawak's 12 zones (from 2027) against Jabatan Mufti
Sarawak's own timetables, and write the copies that the apps' map needs: each
zone's 2026 months, and the parts 01B and 07B.

The times themselves come from JAKIM: scripts/fetch_jakim.py writes SWK01-12 to
MFSWK01-12 (see `files` in data/zones/MY.yaml). Run that first.

Each zone PDF has one page per month, in order, with the columns day, Hijri
day, weekday, Imsak, Subuh, Syuruk, Zohor, Asar, Maghrib, Isyak in 12-hour
times. There is no Dhuha column. The zone number is on the first page.

Details: sources/muftisarawak/sources.yaml. PDFs are cached in
sources/muftisarawak/pdfs/ (not committed).

Usage: python3 scripts/fetch_muftisarawak.py
"""

import calendar
import json
import os
import re
import sys

import pdfplumber
import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_muftiselangor import (  # noqa: E402
    FIELDS, MONTHS, OUT_DIR, ROOT, TIME, copy_legacy, download, to_24h,
)

SOURCES_YAML = os.path.join(ROOT, "sources", "muftisarawak", "sources.yaml")
CACHE_DIR = os.path.join(ROOT, "sources", "muftisarawak", "pdfs")


def parse_pdf(path, year, number):
    """{month: [entries]} for the whole year, checked against the calendar."""
    pages = [p.extract_text() or "" for p in pdfplumber.open(path).pages]
    if not re.search(rf"\bZON {number}\n", pages[0]) or f"TAHUN {year}M" not in pages[0]:
        raise ValueError(f"{path}: not zone {number}, {year}")
    if len(pages) != 12:
        raise ValueError(f"{path}: {len(pages)} pages, expected 12")
    months = {}
    for month, text in enumerate(pages, 1):
        if MONTHS[month - 1] not in text.upper():
            raise ValueError(f"{path}: page {month} is not {MONTHS[month - 1]}")
        entries = []
        for line in text.splitlines():
            parts = line.split()
            times = parts[-7:]
            if len(parts) < 9 or not parts[0].isdigit() or not all(TIME.match(t) for t in times):
                continue
            entry = {"date": f"{year}-{month:02d}-{int(parts[0]):02d}"}
            for field, t in zip(FIELDS, times):
                # to_24h takes any dhuhr before 12:00 as PM; 11:59 never
                # happens here, but check rather than shift it.
                if field == "dhuhr" and int(t.split(":")[0]) == 11:
                    raise ValueError(f"{path}: {entry['date']} Zohor {t}")
                entry[field] = to_24h(field, t)
            ordered = [entry[f] for f in FIELDS]
            if any(a >= b for a, b in zip(ordered, ordered[1:])):
                raise ValueError(f"{path}: {entry['date']} times not in order: {ordered}")
            entries.append(entry)
        expected = [f"{year}-{month:02d}-{d:02d}"
                    for d in range(1, calendar.monthrange(int(year), month)[1] + 1)]
        if [e["date"] for e in entries] != expected:
            raise ValueError(f"{path}: {MONTHS[month - 1]} has {len(entries)} days")
        months[month] = entries
    return months


def differences(zone, year, months):
    """How many times differ from the zone's own files."""
    n = 0
    for month, entries in months.items():
        with open(os.path.join(OUT_DIR, zone, f"{year}-{month:02d}.json")) as f:
            ours = json.load(f)
        n += sum(a[k] != b[k] for a, b in zip(entries, ours) for k in ["date"] + FIELDS)
    return n


def main():
    with open(SOURCES_YAML) as f:
        sources = yaml.safe_load(f)

    def months_of(entry):
        path = os.path.join(CACHE_DIR, entry["year"], f"zon-{entry['number']:02d}.pdf")
        download(entry["url"], path)
        return parse_pdf(path, entry["year"], entry["number"])

    changed = 0
    for year, zones in sources["legacy"].items():
        for zone, source_zone in zones.items():
            changed += copy_legacy(zone, year, source_zone)

    differ = 0
    for entry in sources["pdfs"]:
        n = differences(entry["zone"], entry["year"], months_of(entry))
        print(f"  mufti's zone {entry['number']} vs {entry['zone']}/{entry['year']}: {n} differences")
        differ += n

    print(f"\nDone: {changed} month files changed")
    if differ:
        sys.exit("JAKIM's times differ from the mufti's: see above")


if __name__ == "__main__":
    main()
