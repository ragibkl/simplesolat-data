#!/usr/bin/env python3
"""
Fetch Sarawak's 2027 zones that JAKIM doesn't have yet from Jabatan Mufti
Sarawak, and write them as zones MFSWK01, 04, 05 and 07 (the mufti's numbers),
plus 01B and 07B, the parts of 1 and 7 that came from another JAKIM zone. Also
03, 06 and 08-11, which have a JAKIM zone's times, for the areas.

Each zone PDF has one page per month, in order, with the columns day, Hijri
day, weekday, Imsak, Subuh, Syuruk, Zohor, Asar, Maghrib, Isyak in 12-hour
times. There is no Dhuha column; the mufti gives it elsewhere as about 28
minutes after syuruk (dhuha_after_syuruk in sources.yaml). Zone 5 has JAKIM's
SWK02 Dhuha for now, so the apps show no change there; the areas have the
mufti's (scripts/build_areas.py). The zone number is on the first page.

The script checks that the zones that were the same as a JAKIM zone still are. Details: sources/muftisarawak/sources.yaml. PDFs are cached in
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
    FIELDS, MONTHS, OUT_DIR, ROOT, TIME, copy_legacy, download, to_24h, with_dhuha, write,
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


def add_dhuha(months, year, zone):
    """Put in the JAKIM zone's Dhuha, in the usual place after syuruk."""
    for month, entries in months.items():
        with open(os.path.join(OUT_DIR, zone, f"{year}-{month:02d}.json")) as f:
            theirs = {e["date"]: e["dhuha"] for e in json.load(f)}
        months[month] = [
            {k: v for key in e for k, v in
             ([(key, e[key]), ("dhuha", theirs[e["date"]])] if key == "syuruk" else [(key, e[key])])}
            for e in entries]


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
    for entry in sources["pdfs"]:
        months = months_of(entry)
        if entry.get("dhuha_from"):
            add_dhuha(months, entry["year"], entry["dhuha_from"])
        else:
            months = {m: [with_dhuha(e, sources["dhuha_after_syuruk"]) for e in entries]
                      for m, entries in months.items()}
        n = sum(write(entry["zone"], entry["year"], m, months[m]) for m in months)
        print(f"  {entry['zone']}/{entry['year']}: 12 months, {n} changed")
        changed += n

    differ = 0
    for entry in sources["same_as_jakim"]:
        n = differences(entry["zone"], entry["year"], months_of(entry))
        print(f"  zone {entry['number']} vs {entry['zone']}: {n} differences")
        differ += n

    print(f"\nDone: {changed} month files changed")
    if differ:
        sys.exit("Some zones no longer match their JAKIM zone: see above")


if __name__ == "__main__":
    main()
