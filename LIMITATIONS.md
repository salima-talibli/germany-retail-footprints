# TASK-CRE-35 — Limitations and assumptions

- **Coverage:** 400 discovered OSM records are not a verified census of all German stores. Missing or inconsistent shop/brand/operator tags can cause omissions or secondary facilities to be included. No authoritative chain store list reconciliation was performed.
- **Geometry:** 109 nearby features were rejected (97 non-polygon geometries, 12 unavailable geometries). Supported relations are reconstructed from available member geometry; complex/incomplete relations may be imperfect. Spatial proximity and intersection do not establish property boundaries or ownership.
- **Roof:** 399 footprint proxies are available: 371 standard spatial candidates, 25 shared building footprints and 3 weak-overlap associations requiring review. Entire intersecting building polygons may include areas belonging to other occupants. Footprint area is not roof surface area or usable photovoltaic area; no slope, shading, structural, setback or technical feasibility assessment was performed.
- **Parking:** 47 operator/brand matches and 251 additional heuristic estimates are reported separately; 102 records have no metric. The 50 m and 300 m² thresholds are engineering assumptions, not validated ownership criteria. The nearest-store check considers discovered target stores, not every competing retailer. Different OSM IDs can overlap; operator-matched features may be shared. Do not sum nationwide areas as exclusive property assets without further spatial reconciliation.
- **Duplicates:** One direct site-member alias was excluded from the provisional location view, leaving 399 provisional records, not independently verified physical stores. Seven pairs remain unresolved; nine secondary facility candidates remain flagged. Alias metrics were not merged into canonical metrics.
- **Addresses:** 63 records lack at least one required address component. No external address completion was performed.
- **Source services:** Public Overpass availability, rate limits and historical snapshot support are external dependencies. Retry and cache behaviour was tested, but future service availability is not guaranteed. The requested snapshot is recorded; live runs may yield different results.
- **Database:** PostgreSQL 16.4 / PostGIS 3.4.3 was verified in local Docker only. Company access and official staging DDL have not been confirmed. The supplied schema is proposed; confirm mapping, permissions and unique keys with Tariq before deployment. No company or production database was accessed or written. Upserts do not delete records absent from later snapshots.
- **Testing:** All 63 automated tests passed in both the local Windows environment and Linux Docker with networking disabled. Fresh local database insertion, selective updates and idempotent repeat loading were verified. Regression comparison confirmed four intended roof classification changes and zero unexpected field changes. These checks establish implementation behaviour and internal data consistency, not real-world accuracy. No independent ownership audit or PV feasibility validation was performed.

## Spatial Association and Residual Uncertainty

The final roof-matching methodology recognizes both `shop=mall` and `building=mall` as indicators of potentially shared commercial footprints.

For polygon-based stores, intersections smaller than 1 m² or 1% of the associated building footprint are flagged for manual review. These thresholds are heuristic quality-control parameters rather than independently calibrated criteria.

Three store records require weak-overlap review: Essen, Grevenbroich and Garbsen. Their associated building polygons remain included in the reported footprint proxies. Consequently, these measurements should not be interpreted as verified store-specific roof areas.

### Parking confidence example: Berlin toom

The Berlin toom location illustrates why parking confidence and measurement provenance are stored separately:

- Shared building footprint proxy: 19,176.28 m².
- Operator-matched parking area: NULL.
- Estimated parking area: 11,640.95 m².

The estimated parking area represents a spatial association, not verified ownership or exclusive use.

Across the 400 source records, 47 have operator- or brand-matched parking evidence, 251 have spatial parking estimates, and 102 have no available parking metric.

### Cached response validation

Both cached and freshly retrieved Overpass responses are checked for the presence of every requested store identifier. This safeguard reduces the risk of silently accepting incomplete batch responses but cannot independently guarantee the completeness of surrounding OpenStreetMap features.