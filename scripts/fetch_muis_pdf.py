#!/usr/bin/env python3
"""
Fill Singapore months that data.gov.sg hasn't published yet from MUIS's
yearly prayer timetable PDF (muis.gov.sg, Islamic calendar page).

The PDF has one page per month with lines like
  1/1/2027 Fri 5 44 7 08 1 10 4 34 7 10 8 25
(Subuh, Syuruk, Zohor, Asar, Maghrib, Isyak as "H MM", 12-hour clock).
Imsak is Subuh minus 10 minutes, as in fetch_muis.py (MUIS publishes none).

Checks: every day of the year, times in order, and every day that
data.gov.sg already has must match (at most 1% of times off, which allows
for the odd typo on either side).

Writes only whole months that have no file yet (or are listed in
sources/provisional.json), and lists them there, so fetch_muis.py replaces
them once data.gov.sg publishes. The days are NOT marked "provisional": the
PDF is MUIS's own timetable, the authority's; data.gov.sg is only a more
convenient copy of it (user, 2026-12-22).

Usage: python3 scripts/fetch_muis_pdf.py [--check]
"""

import calendar
import json
import os
import re
import subprocess
import sys

import pdfplumber
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES_YAML = os.path.join(ROOT, "sources", "muis", "sources.yaml")
CACHE_DIR = os.path.join(ROOT, "sources", "muis", "pdfs")
OUT_DIR = os.path.join(ROOT, "data", "prayer-times", "SG", "SGP01")
PROVISIONAL = os.path.join(ROOT, "sources", "provisional.json")
SOURCE_NOTE = "MUIS prayer timetable PDF (muis.gov.sg)"

FIELDS = ["fajr", "syuruk", "dhuhr", "asr", "maghrib", "isha"]
LINE = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})\s+[A-Za-z]+\s+((?:\d{1,2}\s+\d{2}\s*){6})$")


def download(url, path):
    if os.path.exists(path):
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    # The file host (CloudFront) refuses curl's default user agent.
    subprocess.run(["curl", "-sSfL", "-A", "Mozilla/5.0",
                    "-H", "Referer: https://www.muis.gov.sg/resources/islamic-calendar/",
                    url, "-o", tmp], check=True)
    with open(tmp, "rb") as f:
        if f.read(5) != b"%PDF-":
            os.remove(tmp)
            raise RuntimeError(f"not a PDF: {url}")
    os.replace(tmp, path)


def minutes(hhmm):
    return int(hhmm[:2]) * 60 + int(hhmm[3:5])


def hhmm(total):
    total %= 24 * 60
    return f"{total // 60:02d}:{total % 60:02d}"


def parse(path, year):
    days = {}
    for page in pdfplumber.open(path).pages:
        for line in (page.extract_text() or "").splitlines():
            m = LINE.match(line.strip())
            if not m:
                continue
            d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if y != year:
                raise ValueError(f"{path}: line for {y}: {line!r}")
            nums = m.group(4).split()
            entry = {}
            for i, f in enumerate(FIELDS):
                h, mi = int(nums[2 * i]), int(nums[2 * i + 1])
                if (f == "dhuhr" and h < 11) or f in ("asr", "maghrib", "isha"):
                    h += 12
                entry[f] = f"{h:02d}:{mi:02d}"
            date = f"{y}-{mo:02d}-{d:02d}"
            days[date] = {"date": date, "imsak": hhmm(minutes(entry["fajr"]) - 10), **entry}
    expected = 366 if calendar.isleap(year) else 365
    if len(days) != expected:
        raise ValueError(f"{path}: {len(days)} days, expected {expected}")
    for e in days.values():
        times = [e[k] for k in ["imsak"] + FIELDS]
        if times != sorted(times):
            raise ValueError(f"{path}: {e['date']} times not in order: {times}")
    return days


def main():
    check_only = "--check" in sys.argv[1:]
    with open(SOURCES_YAML) as f:
        sources = yaml.safe_load(f)
    provisional = {}
    if os.path.exists(PROVISIONAL):
        with open(PROVISIONAL) as f:
            provisional = json.load(f)

    for entry in sources["pdfs"]:
        year = int(entry["year"])
        path = os.path.join(CACHE_DIR, f"{year}.pdf")
        download(entry["url"], path)
        days = parse(path, year)

        # Days data.gov.sg already has must match.
        compared, diffs = 0, []
        for m in range(1, 13):
            out = os.path.join(OUT_DIR, f"{year}-{m:02d}.json")
            key = f"SG/SGP01/{year}-{m:02d}"
            if not os.path.exists(out) or key in provisional:
                continue
            with open(out) as f:
                for e in json.load(f):
                    for k in ["imsak"] + FIELDS:
                        compared += 1
                        if e[k] != days[e["date"]][k]:
                            diffs.append(f"{e['date']} {k}: data.gov.sg {e[k]}, PDF {days[e['date']][k]}")
        print(f"  {year}: {len(days)} days; {compared} times compared with data.gov.sg, {len(diffs)} differ")
        for d in diffs[:10]:
            print(f"    {d}")
        if compared and len(diffs) > compared / 100:
            sys.exit(f"{year}: too different from data.gov.sg, nothing written")
        if check_only:
            continue

        for m in range(1, 13):
            out = os.path.join(OUT_DIR, f"{year}-{m:02d}.json")
            key = f"SG/SGP01/{year}-{m:02d}"
            if os.path.exists(out) and key not in provisional:
                continue  # data.gov.sg's
            month = [days[d] for d in sorted(days) if d[5:7] == f"{m:02d}"]
            os.makedirs(OUT_DIR, exist_ok=True)
            with open(out, "w") as f:
                json.dump(month, f, indent=2)
                f.write("\n")
            provisional[key] = SOURCE_NOTE
            print(f"    wrote {key} (provisional)")

    if not check_only:
        with open(PROVISIONAL, "w") as f:
            json.dump(dict(sorted(provisional.items())), f, indent=2)
            f.write("\n")


if __name__ == "__main__":
    main()
