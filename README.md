# German DIY store footprints and parking

[Open the atlas file page](atlas/TASK-CRE-35-Footprint-Atlas.html) · [Atlas guide](atlas/source/README.md) · [Data license](DATA_LICENSE.md) · [Limitations](LIMITATIONS.md)

How much building and parking area can be associated with a store using OpenStreetMap? This project connects a Python and PostGIS pipeline to an interactive atlas of 400 German store records.

## Explore the map offline

Download the HTML file from the link above and open it in a browser. Choose **Compare Berlin** to see two stores at the same scale. Then try **Garbsen → Zoom to overlap** to see how a tiny intersection can associate a much larger building with a store.

The map distinguishes parking matched by operator or brand from estimates based on proximity. Building footprints are proxies for roof area. Neither measure establishes ownership.

## Pipeline

Nationwide extraction and spatial enrichment of HORNBACH and toom DIY retail locations in Germany, with reproducible Python processing and an isolated PostgreSQL/PostGIS staging workflow.

## Results

Source snapshot requested: **2026-11-25T20:10:37Z**. Data: © OpenStreetMap contributors (ODbL).

| Metric | Result |
|---|---:|
| Discovered OSM store records | 400 (107 HORNBACH, 293 toom) |
| Provisional location records | 399 |
| Unique nearby OSM features | 50,391 |
| Valid building polygons | 46,395 |
| Valid parking polygons | 3,792 |
| Rejected feature records | 109 |
| Roof footprint proxies | 399 / 400 (99.75%) |
| Operator/brand-matched parking | 47 / 400 (11.75%) |
| Additional heuristic parking estimates | 251 / 400 (62.75%) |
| Parking metric unavailable | 102 / 400 |
| Complete addresses | 337 / 400 (84.25%) |
| Automated tests | 63/63 passed in Linux Docker, networking disabled |

All 400 store records were processed. Local database validation found zero duplicate source keys, invalid or empty stored geometries, incorrect SRIDs, area mismatches or invalid canonical references. These checks establish internal consistency, not real-world ownership or nationwide census completeness.

## Quick start (Docker, Windows CMD)

Prerequisites: Docker Desktop with Linux containers and Docker Compose. The application uses Python 3.13.3 and pinned dependencies. The database image is `postgis/postgis:16-3.4` (tested PostgreSQL 16.4 / PostGIS 3.4.3).

From the repository root, build and run the offline tests and fixture:

```cmd
docker build -t task-cre-35:1.0 .
docker run --rm --network none task-cre-35:1.0
docker run --rm --network none task-cre-35:1.0 python run_fixture.py
```

The build requires access to container/package registries; execution of the tests and fixture does not require internet or a database. The fixture processes two Berlin stores and 365 source features. It writes `output/fixture_results.json` and `output/fixture_report.json` inside the container; mount an output directory if persistent files are needed.

```cmd
docker run --rm --network none -v "%cd%\output:/app/output" task-cre-35:1.0 python run_fixture.py
```

## Nationwide processing

For local Python execution, use Python 3.13.3:

```cmd
python -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements-lock.txt
python -m pip check
python run_pipeline.py --mode tests
```

With `data/germany_stores.json` and `data/germany_nearby.json` present, run:

```cmd
python run_pipeline.py --mode cached
```

This reprocesses the saved snapshot without network requests. A regression run after updating the coordinate transformation API produced an identical final JSON dataset. To obtain a new snapshot instead, use `python run_pipeline.py --mode full`. Full mode requires internet and writable data/output directories; results may differ as OSM changes. Do not run full mode unnecessarily. Overpass requests are batched, cached and retried with backoff; incomplete retrieval must not be treated as complete.

Docker cached processing is also supported by the configured mounts:

```cmd
copy .env.example .env
```

Edit `.env` and replace both `CHANGE_ME` occurrences with the same local-only password (use URL-safe characters). Do not overwrite an existing working `.env`. Then:

```cmd
docker compose build app
docker compose run --rm --no-deps app python run_pipeline.py --mode cached
```

The Compose data mount is read-only, so full live extraction is intended for the local Python workflow.

## Local database integration

**The supplied DDL is a proposed local development schema, not confirmed company DDL.** Confirm the actual target schema, keys and access with Tariq before any company deployment. The loader intentionally restricts its connection to the isolated `iris_dev` environment; no company database writes were performed.

With `.env` configured and the nationwide final outputs available:

```cmd
docker compose up -d --wait db
docker compose build app
docker compose run --rm app python run_pipeline.py --mode load
docker compose exec -T db psql -U iris_user -d iris_dev -P pager=off -v ON_ERROR_STOP=1 < sql\02_validate_staging.sql
```

Fresh database volumes initialize the staging table automatically. For an existing local volume without the table, apply `sql/01_create_staging.sql` with `psql -v ON_ERROR_STOP=1`. The host database port is restricted to loopback port 5433; the application uses the Compose service `db:5432`. The loader uses `DB_URI`, parameterized SQL, a transaction, a stable source primary key and `ON CONFLICT DO UPDATE` with a distinctness check to avoid unnecessary updates. It writes only to `iris_staging.commercial_poi_staging`. No `iris_core` or production writes.

## Fresh database evidence

An isolated Compose test project was used with a new database volume. First load: 400 inserted, 0 failed, 0 → 400 rows (1.14 s). Second load: 0 inserted, 0 updated, 400 unchanged, 400 → 400 rows (1.06 s). Both transactions committed. Reports are in `output/fresh_db_test/`.

To reproduce on a clean test project (choose a new project name if the previous test volume exists; the configured container name must also be free):

```cmd
mkdir output\fresh_db_test
docker compose -p iris-fresh-test -f docker-compose.test.yml up -d --wait db
docker compose -p iris-fresh-test -f docker-compose.test.yml run --rm app
copy output\fresh_db_test\database_load_report.json output\fresh_db_test\first_load_report.json
docker compose -p iris-fresh-test -f docker-compose.test.yml run --rm app
copy output\fresh_db_test\database_load_report.json output\fresh_db_test\second_load_report.json
```

Stop the temporary project with `docker compose -p iris-fresh-test -f docker-compose.test.yml down` when finished. Do not remove the main database volume.

## Methodology

1. Discover German OSM `shop=doityourself` features matching target brand/name/operator prefixes; retain stable OSM type/ID and source snapshot.
2. Fetch surrounding building and parking features within 250 m in batches of 20 stores, with caching, timeouts, retries and completeness checks.
3. Construct points, closed-way polygons, multipolygons (including inner rings) and supported site relations. Validate/repair geometry and transform WGS84 coordinates to ETRS89 / UTM zone 32N (EPSG:25832).
4. Use Shapely STRtree to find intersecting buildings and nearby parking. Union matched polygons before computing square-metre areas. Building footprints are roof proxies, not usable PV areas.
5. Preserve operator/brand-matched surface parking separately from heuristic estimates. Estimates require customer access, surface parking, at least 300 m², distance at most 50 m, no conflicting brand/operator and no equally close or closer discovered target store. Existing operator-matched parking IDs are excluded from estimates.
6. Preserve all 400 source records; consolidate one same-brand direct site member in the provisional location view. Seven nearby pairs remain unresolved and nine records are flagged as possible secondary facilities.
7. Validate JSON geometry, area and identity consistency, then load the proposed staging table and independently query database quality.

## Project files

| File/directory | Purpose |
|---|---|
| `run_pipeline.py` | tests, cached, full and load modes |
| `scrape_stores.py`, `scrape_nearby.py`, `overpass_client.py` | Source extraction and resilience |
| `geometry_utils.py`, `spatial_index.py` | Geometry processing and spatial indexing |
| `validate_stores.py`, `enrich_stores.py`, `improve_parking.py`, `deduplicate_stores.py` | Quality assessment and enrichment |
| `validate_output.py`, `validate_final.py` | Dataset checks |
| `load_to_postgis.py` | Transactional upsert |
| `run_fixture.py`, `fixtures/` | Small offline demonstration |
| `tests/` | Automated tests |
| `sql/` | Proposed DDL and read-only validation queries |
| `Dockerfile`, `docker-compose*.yml` | Reproducible runtime and isolated DB test |
| `requirements-lock.txt` | Tested pinned dependencies |
| `output/commercial_poi_final.json`, `.csv` | Full source-level enriched results |
| `output/commercial_poi_locations.json` | Provisional location view |
| `output/*report.json`, `output/*results.txt`, `output/database_validation.txt` | Quality and execution evidence |

See `SCHEMA_MAPPING.md`, `LIMITATIONS.md` and `DATA_LICENSE.md` for field definitions, assumptions and attribution. Do not publish credentials, local virtual environments or confidential company instructions.
## Final Quality Assurance and Regression Verification

The final review introduced additional safeguards for spatial matching and API cache completeness.

- Shared commercial buildings are identified using both `shop=mall` and `building=mall`.
- Building overlaps below 1 m² or 1% of the building footprint are flagged for review.
- Weakly associated polygons remain included in the footprint proxy to preserve source traceability.
- Cached and fresh Overpass responses undergo identical requested-store completeness checks.
- Incomplete cached responses are rejected and retrieved again.

### Final roof classifications

| Classification | Records |
|---|---:|
| Spatial candidate | 371 |
| Shared building footprint | 25 |
| Weak overlap requiring review | 3 |
| Unavailable | 1 |
| Total | 400 |

### Regression and database verification

The nationwide cached pipeline completed successfully in 29.24 seconds. Four roof classifications changed, with zero unexpected field changes and zero dataset validation issues.

| Database operation | Inserted | Updated | Unchanged |
|---|---:|---:|---:|
| Initial load (original dataset) | 400 | 0 | 0 |
| Repeated load (original dataset) | 0 | 0 | 400 |
| Selective update (improved dataset) | 0 | 4 | 396 |
| Repeated load (improved dataset) | 0 | 0 | 400 |

The final automated test suite contains 63 passing tests, including 11 additional regression tests introduced during the final quality review.

Supporting evidence:

- `output/improvement_comparison_report.json`
- `output/selective_update_report.json`
- `output/database_load_report.json`
- `output/submission_validation_report.json`
- `output/docker_pytest_results.txt`
