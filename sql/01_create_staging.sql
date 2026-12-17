
BEGIN;

-- Local development staging schema
CREATE SCHEMA IF NOT EXISTS iris_staging;

CREATE TABLE IF NOT EXISTS iris_staging.commercial_poi_staging (

    -- Stable source identity
    source_id TEXT PRIMARY KEY,
    canonical_location_id TEXT NOT NULL,

    -- Commercial operator information
    name TEXT,
    brand TEXT NOT NULL
        CHECK (brand IN ('hornbach', 'toom')),

    -- Address information
    city TEXT,
    postcode TEXT,
    street TEXT,
    house_number TEXT,

    -- Projected location
    easting DOUBLE PRECISION NOT NULL,
    northing DOUBLE PRECISION NOT NULL,
    crs TEXT NOT NULL
        CHECK (crs = 'EPSG:25832'),

    -- Spatial geometries
    store_geometry geometry(Geometry, 25832) NOT NULL,
    roof_geometry geometry(MultiPolygon, 25832),
    parking_geometry geometry(MultiPolygon, 25832),
    estimated_parking_geometry geometry(MultiPolygon, 25832),

    -- Area metrics in square metres
    roof_footprint_proxy_m2 DOUBLE PRECISION
        CHECK (roof_footprint_proxy_m2 > 0),

    parking_area_m2 DOUBLE PRECISION
        CHECK (parking_area_m2 > 0),

    estimated_parking_area_m2 DOUBLE PRECISION
        CHECK (estimated_parking_area_m2 > 0),

    -- Quality classification
    roof_status TEXT NOT NULL,
    parking_status TEXT NOT NULL,

    parking_confidence TEXT NOT NULL
        CHECK (
            parking_confidence IN (
                'high_operator_match',
                'medium_spatial_candidate',
                'unavailable'
            )
        ),

    matched_buildings INTEGER NOT NULL
        CHECK (matched_buildings >= 0),

    matched_parking INTEGER NOT NULL
        CHECK (matched_parking >= 0),

    -- Source feature traceability
    building_source_ids JSONB NOT NULL DEFAULT '[]',
    parking_source_ids JSONB NOT NULL DEFAULT '[]',
    estimated_parking_source_ids JSONB NOT NULL DEFAULT '[]',
    unverified_parking_ids JSONB NOT NULL DEFAULT '[]',

    -- Duplicate and facility management
    potential_duplicate BOOLEAN NOT NULL DEFAULT FALSE,
    secondary_facility_candidate BOOLEAN NOT NULL DEFAULT FALSE,
    duplicate_status TEXT NOT NULL,
    include_in_location_view BOOLEAN NOT NULL DEFAULT TRUE,
    related_source_ids JSONB NOT NULL DEFAULT '[]',

    -- Provenance
    source TEXT NOT NULL,
    source_license TEXT NOT NULL,
    requested_snapshot TIMESTAMPTZ NOT NULL,

    -- Database audit timestamps
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    -- Geometry quality constraints
    CONSTRAINT valid_store_geometry
        CHECK (
            ST_IsValid(store_geometry)
            AND NOT ST_IsEmpty(store_geometry)
            AND ST_GeometryType(store_geometry) IN (
                'ST_Point',
                'ST_Polygon',
                'ST_MultiPolygon'
            )
        ),

    CONSTRAINT valid_roof_geometry
        CHECK (
            roof_geometry IS NULL OR
            (
                ST_IsValid(roof_geometry)
                AND NOT ST_IsEmpty(roof_geometry)
            )
        ),

    CONSTRAINT valid_parking_geometry
        CHECK (
            parking_geometry IS NULL OR
            (
                ST_IsValid(parking_geometry)
                AND NOT ST_IsEmpty(parking_geometry)
            )
        ),

    CONSTRAINT valid_estimated_parking_geometry
        CHECK (
            estimated_parking_geometry IS NULL OR
            (
                ST_IsValid(estimated_parking_geometry)
                AND NOT ST_IsEmpty(estimated_parking_geometry)
            )
        ),

    -- Area and geometry must be available together
    CONSTRAINT roof_metric_consistency
        CHECK (
            (roof_geometry IS NULL) =
            (roof_footprint_proxy_m2 IS NULL)
        ),

    CONSTRAINT parking_metric_consistency
        CHECK (
            (parking_geometry IS NULL) =
            (parking_area_m2 IS NULL)
        ),

    CONSTRAINT estimated_parking_metric_consistency
        CHECK (
            (estimated_parking_geometry IS NULL) =
            (estimated_parking_area_m2 IS NULL)
        ),

    -- Check calculated areas against geometries
    CONSTRAINT roof_area_consistency
        CHECK (
            roof_geometry IS NULL OR
            ABS(ST_Area(roof_geometry)
                - roof_footprint_proxy_m2) <= 0.01
        ),

    CONSTRAINT parking_area_consistency
        CHECK (
            parking_geometry IS NULL OR
            ABS(ST_Area(parking_geometry)
                - parking_area_m2) <= 0.01
        ),

    CONSTRAINT estimated_parking_area_consistency
        CHECK (
            estimated_parking_geometry IS NULL OR
            ABS(ST_Area(estimated_parking_geometry)
                - estimated_parking_area_m2) <= 0.01
        ),

    -- Prevent conflicting parking measurements
    CONSTRAINT parking_confidence_consistency
        CHECK (
            (
                parking_confidence = 'high_operator_match'
                AND parking_area_m2 IS NOT NULL
                AND estimated_parking_area_m2 IS NULL
            )
            OR
            (
                parking_confidence = 'medium_spatial_candidate'
                AND parking_area_m2 IS NULL
                AND estimated_parking_area_m2 IS NOT NULL
            )
            OR
            (
                parking_confidence = 'unavailable'
                AND parking_area_m2 IS NULL
                AND estimated_parking_area_m2 IS NULL
            )
        )
);

-- Spatial indexes
CREATE INDEX IF NOT EXISTS idx_commercial_poi_store_geom
ON iris_staging.commercial_poi_staging
USING GIST (store_geometry);

CREATE INDEX IF NOT EXISTS idx_commercial_poi_roof_geom
ON iris_staging.commercial_poi_staging
USING GIST (roof_geometry);

CREATE INDEX IF NOT EXISTS idx_commercial_poi_parking_geom
ON iris_staging.commercial_poi_staging
USING GIST (parking_geometry);

CREATE INDEX IF NOT EXISTS idx_commercial_poi_est_parking_geom
ON iris_staging.commercial_poi_staging
USING GIST (estimated_parking_geometry);

-- Attribute indexes
CREATE INDEX IF NOT EXISTS idx_commercial_poi_brand
ON iris_staging.commercial_poi_staging (brand);

CREATE INDEX IF NOT EXISTS idx_commercial_poi_canonical
ON iris_staging.commercial_poi_staging (canonical_location_id);

COMMENT ON TABLE iris_staging.commercial_poi_staging
IS 'TASK-CRE-35 local development staging table; proposed schema pending confirmation.';

COMMENT ON COLUMN iris_staging.commercial_poi_staging.roof_footprint_proxy_m2
IS 'Building footprint area proxy, not usable photovoltaic roof area.';

COMMENT ON COLUMN iris_staging.commercial_poi_staging.estimated_parking_area_m2
IS 'Heuristic spatial estimate; ownership has not been independently verified.';

COMMIT;
