# TASK-CRE-35 — Proposed staging schema mapping

Target: `iris_staging.commercial_poi_staging`. Local implementation only; official DDL and integration contract require confirmation from Tariq. All geometry columns use SRID 25832. Areas are square metres. Source: `output/commercial_poi_final.json`.

| JSON field(s) | Database column(s) | Type / meaning |
|---|---|---|
| source_id | source_id | TEXT primary key; osm/type/id |
| canonical_location_id | canonical_location_id | TEXT; preferred provisional representation |
| name, brand | same | TEXT; target brands hornbach/toom |
| city, postcode, street, house_number | same | Nullable TEXT; source address tags |
| easting, northing | same | DOUBLE PRECISION; representative point, metres |
| crs | crs | TEXT; EPSG:25832 |
| store_geometry_wkt | store_geometry | Geometry(Geometry,25832); point or polygonal |
| roof_geometry_wkt | roof_geometry | Geometry(MultiPolygon,25832); nullable |
| parking_geometry_wkt | parking_geometry | Geometry(MultiPolygon,25832); nullable |
| estimated_parking_geometry_wkt | estimated_parking_geometry | Geometry(MultiPolygon,25832); nullable |
| roof_footprint_proxy_m2 | same | DOUBLE PRECISION; union footprint area |
| parking_area_m2 | same | DOUBLE PRECISION; operator/brand association |
| estimated_parking_area_m2 | same | DOUBLE PRECISION; heuristic association |
| roof_status, parking_status, parking_confidence | same | TEXT; uncertainty classifications |
| matched_buildings, matched_parking | same | INTEGER; original matched feature counts |
| building_source_ids, parking_source_ids, estimated_parking_source_ids, unverified_parking_ids, related_source_ids | same | JSONB arrays; original feature references / aliases |
| potential_duplicate, secondary_facility_candidate, include_in_location_view | same | BOOLEAN; review and view flags |
| duplicate_status | same | TEXT; canonical/alias/review classification |
| source, source_license | same | TEXT; provenance |
| requested_snapshot | same | TIMESTAMPTZ; requested OSM snapshot |
| store_geometry_type | not separately stored | Derivable with ST_GeometryType(store_geometry) |
| — | created_at, updated_at | TIMESTAMPTZ; database-managed audit timestamps |

Null metrics represent unavailable measurements, not zero area. Polygon inputs are converted with ST_Multi; geometry and area presence must agree. Area tolerance is 0.01 m². Parking confidence is high_operator_match, medium_spatial_candidate or unavailable; original and estimated parking values are mutually exclusive. Four GiST geometry indexes and two attribute indexes supplement the primary key. The loader preserves source records and performs no deletion of stale records; snapshot replacement policy requires agreement before production use.

## Roof Classification Values

| Value | Meaning |
|---|---|
| `spatial_candidate` | Standard spatial association between a store and building footprint. |
| `shared_building_footprint` | Potentially shared commercial footprint identified through `shop=mall` or `building=mall`. |
| `weak_overlap_requires_review` | At least one matched building has a positive intersection below 1 m² or 1% of its footprint area. |
| `shared_building_weak_overlap_review` | Both shared-building and weak-overlap conditions apply. |
| `unavailable` | No suitable building footprint was identified. |

These classifications represent spatial association quality rather than verified property ownership. Weakly associated polygons remain included in the footprint proxy and require further review before downstream energy potential assessments.