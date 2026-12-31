# simplesolat-data

Centralized prayer times data for Malaysia, Singapore, Indonesia, Brunei, Sri Lanka, Turkey, UAE, Bosnia, Albania, Saudi Arabia, Qatar, Oman, and the Sandžak towns of Serbia and Montenegro.

Data is served via Netlify at:

```
https://simplesolat-data.netlify.app/
```

## Using it in your app

Yes, you can. There's no need to ask.

- **Use it freely:** the files on the CDN above, or the API at [api.simplesolat.com](https://api.simplesolat.com), in your app, website or project. Free, no key, no sign-up, commercial or not.
- **Or take a copy:** fork or mirror this repo, [simplesolat-api](https://github.com/ragibkl/simplesolat-api) (run your own API) and the [simplesolat app](https://github.com/ragibkl/simplesolat). It's all open source.
- **Credit the authority:** the prayer times belong to the authority that publishes them (JAKIM, MUIS, KHEU, Kemenag, Diyanet and others; each zone's `source`, or the API's `authority`), so name it where you show the times. If you use our maps, include their credit (see [License](#license)). A mention of simplesolat-data is welcome but optional.
- **Best effort:** the CDN is Netlify's; the API runs on a home server in Malaysia, with no uptime guarantee. For heavy traffic or lower latency, use the CDN files or run your own copy. We try hard not to break file formats or the API.
- **Cache on the device:** fetch a month and keep it, rather than asking every time.
- **Found a new official source, or a mismatch?** Please [open an issue](https://github.com/ragibkl/simplesolat-data/issues). Shared findings help every app.

## Data available

### Countries

```
GET /countries.yaml
```

List of officially supported countries with geojson and mapping file URLs.

```yaml
countries:
  - code: MY
    name: Malaysia
    source: JAKIM
    official_codes: true
    geojson: https://simplesolat-data.netlify.app/geojson/MY-adm2-geojson-20261101.json
    mapping: https://simplesolat-data.netlify.app/mappings/MY-adm2-mapping-20261101.json
    shape_property: shapeName
```

The `shape_property` field tells consumers which geojson property to use as the mapping key (`shapeName` for most countries, `shapeID` for Turkey due to duplicate district names).

A country may also have `maps`: the map in force on each date, each entry applying from its `from` date until the next. Use it when you look up zones for a given date (the simplesolat API does). `geojson` and `mapping` stay the map apps use today, which can switch to a new map a little before its `from` date. For Malaysia, `maps` has JAKIM's own zones only (API v2 follows JAKIM): on 2027-01-01 Selangor's districts become `SGR01`-`09` and Sarawak gets 12 zones, `SWK01`-`12`.

```yaml
    maps:
      - from: "2026-01-01"
        geojson: https://simplesolat-data.netlify.app/geojson/MY-osm-geojson-20261109.json
        mapping: https://simplesolat-data.netlify.app/mappings/MY-osm-mapping-20261109.json
      - from: "2027-01-01"
        geojson: https://simplesolat-data.netlify.app/geojson/MY-osm-geojson-20261109.json
        mapping: https://simplesolat-data.netlify.app/mappings/MY-osm-mapping-20261222.json
```

A dated mapping that only moves some shapes is built from the previous one by `scripts/build_remap.py` (source: `sources/remaps/*.yaml`). Test points for it live in `tests/zone-points/{CC}@{from}.yaml`.

### Zones

```
GET /zones/{CC}.yaml
```

Per-country zone definitions. Each zone has a code, state, location, IANA timezone, and geojson shapes.

```yaml
zones:
  - code: SGR01
    country: MY
    state: Selangor
    location: Gombak, Petaling, Sepang, Hulu Langat, Hulu Selangor
    timezone: Asia/Kuala_Lumpur
    shapes:
      - Gombak
      - Hulu Langat
      - Hulu Selangor
      - Petaling
      - Sepang
```

Available files: `MY.yaml`, `SG.yaml`, `ID.yaml`, `BN.yaml`, `LK.yaml`, `TR.yaml`, `AE.yaml`, `BA.yaml`, `AL.yaml`

A zone may have its own `source` when its times come from a different authority than the rest of the country (otherwise the country's `source` applies). Today only our Malaysian `MF` zones have one:

```yaml
  - code: MFSGR03
    country: MY
    state: Selangor
    location: Petaling
    timezone: Asia/Kuala_Lumpur
    source: Mufti Selangor
    official:
      - { from: "2026-01-01", zone: SGR01, source: JAKIM }
      - { from: "2027-01-01", source: Mufti Selangor }
    hidden: true
```

`official` says what to show people for a zone whose code is ours: the authority's own name for the zone and whose times they are, by date. Use the last entry whose `from` has passed (no `from`: always). `zone` is missing when the authority has no zone names of its own there. Zones without `official` have the authority's own code where the country has `official_codes: true` in `countries.yaml` (Malaysia); elsewhere the codes are ours, so show the place and the source only.

`hidden: true` marks a zone that is in the data ahead of a map change: apps shouldn't list it in zone pickers or zone pages yet (the MFSGR zones until the Selangor map switch in December 2026).

Zone codes follow the authority. Authorities redraw their zones from time to time (JAKIM moved Rompin from PHG02 into the new PHG07 in 2025), and the maps follow them, so look the zone up from the location again rather than storing it once. Codes we create ourselves (like `MFSGR`) are never reused for another place.

`files` says where a zone's times are when it isn't the folder with its own code, by date (the last entry whose `from` has passed; before the first one, its own folder):

```yaml
  - code: SWK05
    files:
      - { from: "2027-01-01", zone: MFSWK05 }
      - { from: "2028-01-01", zone: SWK05 }
```

JAKIM gave `SWK01`-`09` to other places from 2027 (`SWK05` was Sarikei, and is Miri). Apps with an older map still read `SWK05/2027-01.json` for Sarikei, so those files keep the old zones' times, and the new `SWK05`'s are in `MFSWK05`. **If you read the files directly by zone code, follow `files`**, or you get another place's times.

### Prayer times

```
GET /prayer-times/{CC}/{zone_code}/{year}-{month}.json
```

Monthly prayer times per zone. Times are local HH:MM in the zone's timezone.

```json
[
  {
    "date": "2026-01-01",
    "imsak": "05:56",
    "fajr": "06:06",
    "syuruk": "07:17",
    "dhuha": "07:42",
    "dhuhr": "13:19",
    "asr": "16:42",
    "maghrib": "19:17",
    "isha": "20:31"
  },
  ...
]
```

`dhuha` is optional: only included where the authority publishes it (MY from JAKIM or the state's mufti, BN from KHEU, ID from Kemenag). Clients should treat it as missing elsewhere.

Examples:
- `/prayer-times/MY/SGR01/2026-01.json` — Selangor, January 2026
- `/prayer-times/SG/SGP01/2026-04.json` — Singapore, April 2026
- `/prayer-times/ID/JKT01/2026-06.json` — Jakarta, June 2026
- `/prayer-times/BN/BRN01/2026-03.json` — Brunei-Muara, March 2026
- `/prayer-times/LK/LK01/2026-12.json` — Colombo, December 2026
- `/prayer-times/TR/TR9206/2026-01.json` — Ankara, January 2026
- `/prayer-times/AE/AE1/2026-01.json` — Abu Dhabi, January 2026
- `/prayer-times/BA/BA77/2026-01.json` — Sarajevo, January 2026
- `/prayer-times/AL/AL11203/2026-01.json` — Tiranë, January 2026

### Whole-country monthly files

```
GET /prayer-times/{CC}/{YYYY-MM}.json
```

Every zone of a country for one month in one file: `{"SGR01": [ ...entries ], ...}`, each zone's entries exactly as in its own file. For apps that keep a whole country on the phone (offline travel): one request per country per month (about 11 KB compressed for Malaysia, 100 KB for Indonesia, 200 KB for Turkey). Generated at deploy by `scripts/build_country_files.py` from the per-zone files, which stay the source.

### GeoJSON

```
GET /geojson/{CC}-{adm}-geojson-{date}.json
```

Administrative boundary data for GPS-to-zone resolution, from [geoBoundaries](https://www.geoboundaries.org/) (Malaysia: from OpenStreetMap, see below). Unmodified, except Malaysia, Indonesia and the UAE. Malaysia: since 2026-11-09 the districts come from OpenStreetMap (`scripts/fetch_osm_my_districts.py`, then `scripts/build_my_map.py`), checked against DOSM's official district map (`scripts/crosscheck_my_map.py`) and the test points; geoBoundaries' older outlines put parts of Telupid, Beluran, Tenom, Subis and Padawan in the wrong zone (thanks to Yusuf of Solatla for the comparison that found them). JAKIM zones that a district map can't express (Zon Khas hilltops, Rompin's mukim split, Belum and Temengor, Tioman, Pulau Aur, Putrajaya) are carved out of the districts as their own shapes by `scripts/patch_my_zones.py` (sources and reasoning in the script; mukims from geoBoundaries ADM3, CC BY 4.0). Thanks to Afiq Hazwan (MySolat) for reporting them. simplesolat's original Malaysian zone map came from [mptwaktusolat's jakim.geojson](https://github.com/mptwaktusolat/jakim.geojson) by Muhammad Fareez Iqmal, which inspired this dataset. Indonesia: Kemenag's remote island zones and Kota Sofifi are carved out of their regencies, Kepulauan Seribu (no geometry upstream) gets a box over its islands, and lake shapes join a neighbouring regency, by `scripts/patch_id_zones.py`. UAE: the emirate map is split into Awqaf's areas by the nearest town in Awqaf's own town list (`sources/awqaf/places.json`), with islands and mountain tops as small circles, by `scripts/patch_ae_zones.py`.

Older dated files stay published for apps that still point to them.

### World map (country of a location)

`geojson/world-adm0-20261028.json`: every country's outline (Natural Earth 1:10m admin-0 countries, public domain, simplified; properties `ISO_A2`, `NAME`), the same map the app bundles. Apps and the API use it to find the country of a location outside the official zones, then the calculation method for that country from `methods.yaml`. Rebuilt by the app repo's `scripts/build-countries-adm0.sh`.

### Location → zone tests

`tests/zone-points/{CC}.yaml` lists points and the zone each must resolve to (every country with more than one zone except Albania; for Malaysia: one per JAKIM zone, every special zone, and nearby towns that must keep their normal zone). `python3 scripts/verify_data.py zones` also checks that every map shape has a zone and every zone a shape (exceptions listed in the script), and checks the points the way the app does (point in polygon, else the nearest shape within about 4 km, then mapping), and CI runs it whenever a map, mapping or zone list changes.

### Mappings

```
GET /mappings/{CC}-{adm}-mapping-{date}.json
```

Maps geojson shape property to zone code and state. Derived from zone files via `scripts/generate_mappings.py`. Key is `shapeName` or `shapeID` depending on country's `shape_property`.

## How to use

### GPS to prayer times (mobile app flow)

1. Detect country from GPS using ADM0 geojson (bundled in app)
2. Fetch `/countries.yaml` (cache 1 month) — check if country is officially supported
3. If supported, fetch the country's geojson and mapping files (cache indefinitely by URL — new URL in countries.yaml = new data, delete old cached file)
4. Point-in-polygon lookup: GPS → `result.properties[shape_property]` → mapping → zone code
5. Fetch `/zones/{CC}.yaml` (cache 1 month) — get zone timezone
6. Fetch `/prayer-times/{CC}/{zone}/{year}-{month}.json` for current + next month
7. Convert local HH:MM to absolute time using the zone's IANA timezone for comparison with `Date.now()`

### Manual zone selection (web app flow)

1. Fetch `/countries.yaml` (cache 1 month) for country list
2. Fetch `/zones/{CC}.yaml` (cache 1 month) for zone list — use `state` for grouping, `location` for display
3. User selects zone
4. Fetch `/prayer-times/{CC}/{zone}/{year}-{month}.json` for current + next month

## Data sources

| Country | Source | Type | Update frequency |
|---------|--------|------|-----------------|
| MY | [JAKIM e-solat](https://www.e-solat.gov.my) | API | CI monthly (27th/28th) |
| MY (Sabah, months JAKIM hasn't published) | [Pejabat Mufti Negeri Sabah](https://mufti.sabah.gov.my/takwim-cerapan/) | PDF (yearly poster) | Manual (`fetch_muftisabah.py`), replaced by JAKIM's |
| MY (Selangor districts, `MFSGR01`–`09`) | [Jabatan Mufti Negeri Selangor](https://www.muftiselangor.gov.my/takwim-solat/) | PDF | Manual, yearly (`fetch_muftiselangor.py`) |
| SG | [data.gov.sg](https://data.gov.sg) | API | CI monthly (27th/28th) |
| SG (months data.gov.sg hasn't published) | [MUIS prayer timetable PDF](https://www.muis.gov.sg/resources/islamic-calendar/) | PDF | Manual (`fetch_muis_pdf.py`), replaced by data.gov.sg's |
| ID | [EQuran.id](https://equran.id) | API | CI monthly (27th/28th) |
| BN | [KHEU Taqwim PDF](https://www.mora.gov.bn) | PDF | Manual, yearly |
| LK | [ACJU PDFs](https://www.acju.lk/prayer-times/) | PDF (perpetual table) | Offline, `fetch_acju.py <year>` |
| TR | [Diyanet](https://namazvakitleri.diyanet.gov.tr) | Web scrape | CI monthly (27th/28th) |
| AE | [AWQAF](https://www.awqaf.gov.ae) | API | CI monthly (27th/28th) |
| BA | [IZ BiH Vaktija](https://vaktija.ba) (via [vaktija.ba dataset](https://github.com/vaktija/vaktija.ba)) | Static dataset | Offline, regenerate yearly |
| AL | [KMSH](https://kmsh.al) (Diyanet data, via [namaz.kmsh.al](https://namaz.kmsh.al)) | Web scrape | CI monthly (with TR) |
| RS, ME | [IZ BiH Vaktija](https://vaktija.ba) (Sandžak towns) | Static dataset | Offline, regenerate yearly |
| SA | [KACST Umm al-Qura](https://www.ummulqura.org.sa) | API | CI monthly (27th) |
| QA | [Ministry of Awqaf](https://www.islam.gov.qa) | API | CI monthly (27th) |
| OM | [Ministry of Endowments and Religious Affairs](https://www.mara.gov.om) (official method) | Generated | CI monthly (27th) |

**Note on BA (Bosnia):** The authority is the **Islamic Community in Bosnia & Herzegovina (IZ BiH / Rijaset)**, which publishes the official Vaktija. Unlike the others, this Vaktija is a **perpetual** table — Sarajevo base times plus fixed per-city/month offsets that repeat every year (only DST varies) — so it's committed as a static dataset (`sources/vaktija/vaktija.json`) and regenerated offline per year via `scripts/fetch_vaktija.py`, with no runtime API. The data comes from the long-standing, canonical [vaktija.ba](https://vaktija.ba) (500k+ users), whose tabular structure matches the official IZ BiH takvim; we treat it as the authoritative source.

**Note on RS and ME (Serbia, Montenegro):** Only Sandžak. The IZ BiH Vaktija also covers 11 Sandžak towns (6 in Serbia, 5 in Montenegro), published as zones `RS{id}` / `ME{id}` (same vaktija location ids, same times as the `BA{id}` copies, which stay for existing users). Their maps hold only those municipalities (geoBoundaries SRB ADM2 / MNE ADM1, ODbL, via `scripts/build_sandzak_shapes.py`), so the rest of either country finds no zone and gets calculated times.

**Note on Sabah (MY):** When JAKIM's e-Solat hasn't published a Sabah month yet, `scripts/fetch_muftisabah.py` fills it from the Sabah mufti's yearly poster (Takwim Waktu Solat 1448H, one per zone; their zones are JAKIM's SBH01–09 and they name JAKIM's Panel Pakar Falak as the source). The poster's merged cells are read by their borders; every day JAKIM has already published must match (1448H: 14,248 of 14,256 times identical, 8 off by 1 minute at the edge of a merged cell). Only whole months without a file are written, and they're listed in `sources/provisional.json`, so `fetch_jakim.py` replaces them as soon as JAKIM publishes. 1448H covers 17 Jun 2026 – 5 Jun 2027, so it fills January–May 2027. Their days carry `"provisional": true`; JAKIM's days don't.

**Note on Selangor (MY):** From 1 January 2027 **Jabatan Mufti Negeri Selangor** publishes one timetable per district (9 districts) instead of three zones. JAKIM published them later, as `SGR01`–`09` with the same times. Before that, `scripts/fetch_muftiselangor.py` read the mufti's district PDFs (`sources/muftiselangor/sources.yaml`) into zones `MFSGR01`–`09` (`source: Mufti Selangor`; Dhuha is 25 minutes after syuruk, from the note on every page). For 2026 each district zone is a copy of the JAKIM zone it belonged to (the mufti's own 2026 tables match JAKIM's SGR01–03: 3 differences of 1 minute in 7,665 times). The apps' map has the `MFSGR` zones in December 2026 and moves to JAKIM's `SGR01`–`09` in January 2027; `maps` and the areas have `SGR01`–`09` from 2027.

**Note on Penang Hill (MY):** **Mufti Pulau Pinang** adjusts two times for the top of Bukit Bendera (813 m): Syuruk 4 minutes earlier and Maghrib 4 minutes later than the rest of Penang. JAKIM has no zone for it, so the apps' map has `MFPNG02` (`PNG01` with those adjustments, `scripts/derive_penang_hill.py`); `maps` and API v2 don't. The mufti gives no border, so the 1.7 km circle around the ridge is our best effort (`scripts/patch_my_penang_hill.py`). It covers the buildings above 500 m that OpenStreetMap has there: the mufti's general rule for high places is 3 minutes at 500–800 m and 4 at 800–1,000 m ([Kosmo, 22 February 2026](https://www.kosmo.com.my/2026/02/22/video-buka-puasa-lewat-3-minit-di-aras-80-ke-atas-menara-merdeka-118/)). Lower down in the circle, Maghrib is 1–2 minutes later than that rule, never earlier.

**Note on Sarawak (MY):** From 1 January 2027 Sarawak has 12 zones instead of 9 (**Jabatan Mufti Sarawak**). JAKIM's e-Solat has had them since the end of December 2026 as `SWK01`-`12`, with the mufti's numbers, reusing `SWK01`-`09` for other places. All 12 have exactly the times of the mufti's own PDFs, every day of 2027 (`scripts/fetch_muftisarawak.py` checks this), and we use JAKIM's, Dhuha included (22-26 minutes after syuruk; the mufti's timetables have none). The times are in `MFSWK01`-`12`, codes that are never reused; `files` (above) points `SWK01`-`12` to them. The mufti defines the zones by lists of places; the only map is a simplified drawing on poster 058/2026. So zones follow administrative borders, and the drawing is used only where a zone splits a district without one: Bario and Ba'kelalan, Merapok, Long Busang (`scripts/patch_my_sarawak.py`). Those borders can be several km off. The 2026 months of `MFSWK01`-`12` are copies of the JAKIM zones the places were in; Bario and Bukit Mabong came from different ones than the rest of zones 1 and 7, so the apps' map had them as `MFSWK01B` and `MFSWK07B` in December 2026.

**Note on SA (Saudi Arabia):** The authority is **KACST**, which publishes the official **Umm al-Qura** calendar ([ummulqura.org.sa](https://www.ummulqura.org.sa)). It lists 173 official cities and governorates with coordinates (`sources/ummulqura/cities.json`) and its API computes the times for a point, so `scripts/fetch_ummulqura.py` asks it only for those official points (zones `SA{id}`, whole years ahead). The map splits the country by nearest official city (`scripts/patch_sa_zones.py`, geoBoundaries SAU ADM0, ODbL). KACST publishes no separate imsak (the fast starts at fajr): imsak = fajr.

**Note on QA (Qatar):** The authority is the **Ministry of Awqaf and Islamic Affairs** ([islam.gov.qa](https://www.islam.gov.qa)), one national timetable (zone `QA01`), fetched a day per call by `scripts/fetch_qatar.py`; Fridays list Jummah in place of Dhuhr. No separate imsak: imsak = fajr. Map: geoBoundaries QAT ADM0 (ODbL) via `scripts/build_qa_map.py`.

**Note on OM (Oman):** The **Ministry of Endowments and Religious Affairs** publishes no timetable: its official app ("تقويم عُمان") computes the times on the phone for 101 official cities. `scripts/fetch_oman.py` is a line-by-line port of that calculation (fajr/isha 18°, Shafi'i asr, UTC+4, +5 min on dhuhr, asr and maghrib, the app's rounding), run for the ministry's cities (`sources/mara/cities.json`) and published as tables, like Bosnia's vaktija; checked against the app's own code (768/768 city-days identical). Five cities in the app's table have decimal degrees in the minutes columns, which the app misreads (times 1–4 min early); we use their real positions. No imsak or duha in the app: imsak = fajr. Map: nearest official city (`scripts/patch_om_zones.py`, geoBoundaries OMN ADM0, ODbL).

**Note on AL (Albania):** The authority is the **Muslim Community of Albania (KMSH)**, which publishes **Diyanet's** (Turkey, Presidency of Religious Affairs) prayer times for Albanian cities on its own site ([namaz.kmsh.al](https://namaz.kmsh.al)) — verified by an exact match to Diyanet's data. So Albania is fetched from Diyanet's international database using the **same scraper as Turkey** (`scripts/fetch_diyanet.py AL`), just with the 20 Albanian city IDs. Zone codes are `AL{diyanetId}`.

## Areas (Malaysia)

JAKIM's zone codes change meaning (`SGR02` is Kuala Selangor in 2026 and Gombak in 2027), so each shape on the apps' map also has a permanent ID, such as `MY-SWK-MIRI`. `data/areas/MY.yaml` lists them, and which zone's timetable each follows from which date. **An ID is never changed or reused.** When a district moves to another zone, only the table changes; when a district is split, the new part gets a new ID.

`scripts/build_areas.py` writes `prayer-times/MY/<ID>/<YYYY-MM>.json` at deploy, in the same format as a zone's files. From 2027 every area follows a JAKIM zone, except the top of Penang Hill (`MFPNG02`). Sarawak's are listed as `MFSWK01`-`12`, where JAKIM's `SWK01`-`12` times are. The apps don't use the areas yet, and the whole-country files don't include them. `scripts/check_areas.py` checks that the IDs are permanent and that every area has the times the apps show there; on pull requests it lists the areas whose times change, from when, and by how much.

## Inclusion criteria

This repo mirrors authorities that give **specific per-zone, per-day** prayer times that mosques actually azan from, whether as a published table, an official API (Saudi Arabia) or an official app whose calculation we can reproduce exactly (Oman). When the official body publishes only a general calculation method, the [mobile app](https://github.com/ragibkl/simplesolat) falls back to client-side calculation via [adhan-js](https://github.com/batoulapps/adhan-js) — no entry needed here.

- ✅ Authority publishes specific times mosques call azan from (e.g., JAKIM's per-zone times — these differ from generic Karachi-method calc by several minutes due to per-zone empirical adjustments)
- ❌ Authority publishes only a general calculation method (e.g., Karachi) — calc fallback handles this
- ❌ No authoritative central body exists — calc fallback handles this

### Investigated and excluded

**Bangladesh (BD)** — Islamic Foundation Bangladesh publishes an annual Ramadan PDF (per-district, 30 days, sehri/fajr/iftar only) and a printed "permanent prayer schedule" (Dhaka base + sehri/iftar offsets for 63 other districts, sample dates only — not daily). Neither is a queryable per-district full-prayer service. IF blesses the **University of Karachi method** (18°/18°); modern BD apps (Muslim Bangla, Ibadah, Muslim Pro) and republishers (kivabe.com, ihadis.com) all use Karachi-method GPS calculation. Mobile calc fallback should use `Karachi` for BD.

### Candidates being evaluated

| Country | Authority | Source | Notes |
|---------|-----------|--------|-------|
| Morocco | Habous Ministry | [habous.gov.ma](https://habous.gov.ma) | Unofficial GitHub scraper exists |

## Known data gaps

- Diyanet TR: Çukurova (Adana) and Akköy (Denizli) removed from Diyanet's district list — dropped from our zones; covered by central metro zones TR9146/TR9392
- Diyanet TR: 2 geoBoundaries shapes unmapped (Hamur, Merkez) — not in Diyanet district list

## Caching recommendations

Servers that cache a lot of this data can poll `version.json` (about 60 bytes) and reload when it changes: `lists` covers countries, zones, areas, methods, maps and mappings; `times` covers the prayer times. It's built by `scripts/build_version.py`. For a few files, as in an app, checking their ETags is enough.

| Data | Cache duration | Invalidation |
|------|---------------|-------------|
| countries.yaml | 1 month | Refetch monthly |
| zones/{CC}.yaml | 1 month | Refetch monthly |
| GeoJSON / mappings | Indefinite | URL change in countries.yaml |
| Prayer times | Until month passes | Fetch current + next month |

## Contributing

To add a new country or fix data issues, see [docs/maintenance.md](docs/maintenance.md).

For how the data pipeline, mapping system, and zone resolution work, see [docs/architecture.md](docs/architecture.md).

## Setup

```bash
pip install -r requirements.txt
playwright install chromium  # needed for Turkey, Albania, and UAE fetch scripts
```

## License

The scripts and the way the data is put together are under the [MIT License](LICENSE). The data itself comes from the sources listed in [Data sources](#data-sources) and keeps their terms: prayer times belong to the authorities that publish them.

Singapore: contains information from Muslim Prayer Timetable (consolidated) accessed from [data.gov.sg](https://data.gov.sg/datasets/d_a6a206cba471fe04b62dd886ef5eaf22/view), which is made available under the terms of the [Singapore Open Data Licence version 1.0](https://data.gov.sg/open-data-licence). Until data.gov.sg publishes a year, its months come from MUIS's own yearly prayer timetable PDF on [muis.gov.sg](https://www.muis.gov.sg/resources/islamic-calendar/) (`scripts/fetch_muis_pdf.py`: MUIS's own timetable, so not marked provisional; replaced automatically by data.gov.sg's copy when it's published). MUIS's 2026 PDF matched data.gov.sg on 2,189 of 2,190 times; the other was a data.gov.sg typo.

Malaysia's map (`MY-osm-geojson-*`, from 2026-11-09) is built from OpenStreetMap districts by `scripts/build_my_map.py`: district boundaries © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), and the built map is published under the [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The Rompin mukims inside it come from geoBoundaries MYS ADM3 ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). The file carries this credit in its `attribution` field.

The other boundary files come from geoBoundaries, and each keeps the licence geoBoundaries gives it:

| File | Licence |
|------|---------|
| AE adm1, LK adm2, SG adm0, TR adm2, RS adm2, ME adm1, SA adm0, QA adm0, OM adm0 | [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) |
| AL adm2 | [CC BY 2.5](https://creativecommons.org/licenses/by/2.5/) |
| MY adm2 (older files, up to 2026-11-02) | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) |
| ID adm2 | [CC BY 3.0 IGO](https://creativecommons.org/licenses/by/3.0/igo/) |
| BA adm3, BN adm1 | Public domain |

Check the geoBoundaries metadata for a file before relying on this table, since the licence can change when a boundary is updated.
