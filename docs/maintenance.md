# Maintenance

## Yearly tasks

### API sources (JAKIM, MUIS, EQuran, AWQAF)

CI handles these automatically. Verify data is flowing:

```bash
python3 scripts/verify_data.py              # all checks, current year
python3 scripts/verify_data.py 2027         # all checks, specific year
```

If CI fails, check GitHub Actions logs. Common issues:
- MUIS: API key expired → regenerate at data.gov.sg, update GitHub secret
- EQuran: 404 for specific zones → fill manually from KEMENAG (bimasislam.kemenag.go.id)
- JAKIM: API down → retry via workflow_dispatch, data usually comes back
- JAKIM corrects times after we fetched them → `check_jakim_times.yml` compares weekly and opens an issue; `scripts/check_jakim_times.py` says how to take or keep each difference
- AWQAF: token extraction fails → WAF may be blocking CI IPs, run manually

### PDF sources (KHEU, ACJU)

Run manually when new PDFs are published (typically early in the year).

**KHEU (Brunei):**
1. Check `https://www.mora.gov.bn` for new Taqwim PDF
2. Update URL in `sources/kheu/sources.yaml`
3. Run `python3 scripts/fetch_kheu.py`
4. Review output, commit via PR

**ACJU (Sri Lanka):**
1. Check `https://www.acju.lk/prayer-times/` for new PDFs
2. Save the page HTML locally, extract PDF URLs
3. Update `sources/acju/sources.yaml` with new URLs
4. Run `python3 scripts/fetch_acju.py`
5. Review output, commit via PR

### Web scrape (Diyanet)

Run manually, typically once a year when new data is available.

```bash
python3 scripts/fetch_diyanet.py 2027
```

The script:
1. Launches headless browser to extract WAF cookies (requires Playwright)
2. Curls each district page with cookies (~15 min for 867 districts)
3. Parses yearly HTML tables
4. Writes monthly JSON files

If the WAF blocks you, the script auto-retries cookie extraction. If Diyanet changes their page structure, the HTML parser may need updating.

## Adding a new country

### 1. Find the official source

Look for government or religious authority prayer time data:
- API (best) — stable, automatable
- PDF (good) — authoritative, yearly publication
- Web page (acceptable) — may need scraping

Avoid third-party calculation APIs — the whole point is official published data.

### 2. Create zone definitions

Create `data/zones/{CC}.yaml`:

```yaml
zones:
  - code: XX01
    country: XX
    state: Province Name
    location: District Name
    timezone: Region/City
    shapes:
      - GeoBoundaries shapeName or shapeID
```

**Zone code convention:** country prefix + upstream ID or sequential number.

**Shapes:** match geoBoundaries features to zones. For countries with duplicate district names, use `shapeID` instead of `shapeName`.

### 3. Get geoBoundaries data

Download from [geoBoundaries.org](https://www.geoboundaries.org/):

```
https://www.geoboundaries.org/api/current/gbOpen/{ISO3}/ADM2/
```

Save as `data/geojson/{CC}-adm{N}-geojson-{YYYYMMDD}.json`. Use the file unmodified.

### 4. Generate mapping

```bash
python3 scripts/generate_mappings.py
```

This creates `data/mappings/{CC}-adm{N}-mapping-{date}.json` from the zone shapes.

### 5. Write fetch script

Create `scripts/fetch_{source}.py`. The script should:
- Read zone list from `data/zones/{CC}.yaml`
- Skip existing files (idempotent)
- Validate output (times in order, correct day count per month)
- Handle errors gracefully (log and continue)

### 6. Update countries.yaml

Add entry to `data/countries.yaml`:

```yaml
  - code: XX
    name: Country Name
    source: Authority Name
    geojson: https://simplesolat-data.netlify.app/geojson/{CC}-adm{N}-geojson-{date}.json
    mapping: https://simplesolat-data.netlify.app/mappings/{CC}-adm{N}-mapping-{date}.json
    shape_property: shapeName  # or shapeID if duplicate district names
```

### 7. Fetch and verify

```bash
python3 scripts/fetch_{source}.py
python3 scripts/verify_data.py           # runs all checks
python3 scripts/verify_data.py 2026 {CC} # specific year/country
```

### 8. Submit PR

Include: zones file, geojson, mapping, countries.yaml update, fetch script, source URLs, prayer time data.

## Troubleshooting

### Data gaps or validation issues

```bash
python3 scripts/verify_data.py           # runs all checks
python3 scripts/verify_data.py 2026 ID   # specific year/country
```

This checks: zone collisions, next month availability, year completeness, prayer time ordering, and day counts.

If upstream returns no data, fill manually from an alternative official source (e.g. KEMENAG for Indonesia).

### Mapping regeneration

If you update zone shapes or fix a mapping bug:

```bash
python3 scripts/generate_mappings.py                  # same date as geojson
python3 scripts/generate_mappings.py --date 20260405  # new date to bust caches
```

Remember to update the mapping URL in `countries.yaml` if the datestamp changed.

### Diyanet WAF issues

If the headless browser can't extract cookies:
1. Check if the site is up: `curl -I https://namazvakitleri.diyanet.gov.tr`
2. Try clearing the cookie cache: `rm -rf sources/diyanet/cookies/`
3. If consistently blocked, the WAF detection may have changed — check Playwright stealth settings

### AWQAF token issues

If the headless browser can't extract the auth token:
1. Clear token cache: `rm -rf sources/awqaf/cookies/`
2. Check if the site is up: `curl -I https://www.awqaf.gov.ae`
3. Token is valid 20 min, cached 15 min — if running in CI and blocked, run locally instead
