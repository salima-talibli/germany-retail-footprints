
BEGIN TRANSACTION READ ONLY;

-- 1. Database environment
SELECT
    current_database() AS database_name,
    current_setting('server_version') AS postgres_version,
    PostGIS_Lib_Version() AS postgis_version;


-- 2. Record counts and identity validation
SELECT
    COUNT(*) AS total_records,
    COUNT(DISTINCT source_id) AS unique_source_ids,
    COUNT(*) - COUNT(DISTINCT source_id) AS duplicate_ids,
    COUNT(*) FILTER (
        WHERE include_in_location_view
    ) AS provisional_locations
FROM iris_staging.commercial_poi_staging;


-- 3. Commercial operator coverage
SELECT
    brand,
    COUNT(*) AS source_records,
    COUNT(roof_geometry) AS roof_metrics,
    COUNT(parking_geometry) AS operator_matched_parking,
    COUNT(estimated_parking_geometry) AS estimated_parking,
    COUNT(*) FILTER (
        WHERE parking_confidence = 'unavailable'
    ) AS parking_unavailable
FROM iris_staging.commercial_poi_staging
GROUP BY brand
ORDER BY brand;


-- 4. Geometry validity and CRS verification
WITH geometries AS (
    SELECT
        source_id,
        'store' AS geometry_type,
        store_geometry AS geom
    FROM iris_staging.commercial_poi_staging

    UNION ALL

    SELECT
        source_id,
        'roof',
        roof_geometry
    FROM iris_staging.commercial_poi_staging

    UNION ALL

    SELECT
        source_id,
        'parking',
        parking_geometry
    FROM iris_staging.commercial_poi_staging

    UNION ALL

    SELECT
        source_id,
        'estimated_parking',
        estimated_parking_geometry
    FROM iris_staging.commercial_poi_staging
)
SELECT
    geometry_type,
    COUNT(geom) AS available_geometries,
    COUNT(*) FILTER (
        WHERE geom IS NULL
    ) AS missing_geometries,
    COUNT(*) FILTER (
        WHERE geom IS NOT NULL
        AND NOT ST_IsValid(geom)
    ) AS invalid_geometries,
    COUNT(*) FILTER (
        WHERE ST_IsEmpty(geom)
    ) AS empty_geometries,
    COUNT(*) FILTER (
        WHERE ST_SRID(geom) <> 25832
    ) AS incorrect_srid
FROM geometries
GROUP BY geometry_type
ORDER BY geometry_type;


-- 5. Area consistency
SELECT
    COUNT(*) FILTER (
        WHERE ABS(
            ST_Area(roof_geometry)
            - roof_footprint_proxy_m2
        ) > 0.01
    ) AS roof_area_mismatches,

    COUNT(*) FILTER (
        WHERE ABS(
            ST_Area(parking_geometry)
            - parking_area_m2
        ) > 0.01
    ) AS parking_area_mismatches,

    COUNT(*) FILTER (
        WHERE ABS(
            ST_Area(estimated_parking_geometry)
            - estimated_parking_area_m2
        ) > 0.01
    ) AS estimated_parking_area_mismatches

FROM iris_staging.commercial_poi_staging;


-- 6. Parking confidence distribution
SELECT
    parking_confidence,
    COUNT(*) AS records,
    ROUND(
        100.0 * COUNT(*) /
        SUM(COUNT(*)) OVER (),
        2
    ) AS percentage
FROM iris_staging.commercial_poi_staging
GROUP BY parking_confidence
ORDER BY parking_confidence;


-- 7. Physical-location duplicate classifications
SELECT
    duplicate_status,
    COUNT(*) AS records
FROM iris_staging.commercial_poi_staging
GROUP BY duplicate_status
ORDER BY duplicate_status;


-- 8. Check canonical location references
SELECT
    COUNT(*) AS invalid_canonical_references
FROM iris_staging.commercial_poi_staging AS child
LEFT JOIN iris_staging.commercial_poi_staging AS parent
    ON child.canonical_location_id = parent.source_id
WHERE parent.source_id IS NULL
   OR parent.brand <> child.brand
   OR NOT parent.include_in_location_view
   OR parent.canonical_location_id <> parent.source_id;


-- 9. Address completeness
SELECT
    COUNT(*) AS total_records,
    COUNT(*) FILTER (
        WHERE city IS NOT NULL
          AND postcode IS NOT NULL
          AND street IS NOT NULL
          AND house_number IS NOT NULL
          AND BTRIM(city) <> ''
          AND BTRIM(postcode) <> ''
          AND BTRIM(street) <> ''
          AND BTRIM(house_number) <> ''
    ) AS complete_addresses
FROM iris_staging.commercial_poi_staging;


-- 10. Verify spatial and attribute indexes
SELECT
    indexname,
    indexdef
FROM pg_indexes
WHERE schemaname = 'iris_staging'
AND tablename = 'commercial_poi_staging'
ORDER BY indexname;


-- 11. Verify projected locations against German
-- approximate geographic bounds
WITH locations AS (
    SELECT
        source_id,
        ST_Transform(
            ST_SetSRID(
                ST_MakePoint(easting, northing),
                25832
            ),
            4326
        ) AS geom
    FROM iris_staging.commercial_poi_staging
)
SELECT
    COUNT(*) FILTER (
        WHERE NOT (
            ST_X(geom) BETWEEN 5.5 AND 15.5
            AND ST_Y(geom) BETWEEN 47 AND 55.2
        )
    ) AS locations_outside_approximate_germany_bounds
FROM locations;


COMMIT;
