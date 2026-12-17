
import os
import json
import time
import logging

from pathlib import Path
from collections import Counter

import psycopg

from psycopg import sql
from psycopg.types.json import Jsonb
from dotenv import load_dotenv
from sqlalchemy.engine import make_url


BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"

INPUT_FILE = OUTPUT_DIR / "commercial_poi_final.json"
REPORT_FILE = OUTPUT_DIR / "database_load_report.json"

SCHEMA = "iris_staging"
TABLE = "commercial_poi_staging"
SRID = 25832

logger = logging.getLogger(__name__)


# Explicit mapping from JSON fields to database columns
ATTRIBUTE_COLUMNS = [
    "source_id",
    "canonical_location_id",
    "name",
    "brand",
    "city",
    "postcode",
    "street",
    "house_number",
    "easting",
    "northing",
    "crs",
    "roof_footprint_proxy_m2",
    "parking_area_m2",
    "estimated_parking_area_m2",
    "roof_status",
    "parking_status",
    "parking_confidence",
    "matched_buildings",
    "matched_parking",
    "potential_duplicate",
    "secondary_facility_candidate",
    "duplicate_status",
    "include_in_location_view",
    "source",
    "source_license",
    "requested_snapshot"
]

JSON_COLUMNS = [
    "building_source_ids",
    "parking_source_ids",
    "estimated_parking_source_ids",
    "unverified_parking_ids",
    "related_source_ids"
]

GEOMETRY_COLUMNS = {
    "store_geometry": "store_geometry_wkt",
    "roof_geometry": "roof_geometry_wkt",
    "parking_geometry": "parking_geometry_wkt",
    "estimated_parking_geometry":
        "estimated_parking_geometry_wkt"
}

ALL_COLUMNS = (
    ATTRIBUTE_COLUMNS
    + JSON_COLUMNS
    + list(GEOMETRY_COLUMNS)
)


def load_records():

    with open(INPUT_FILE, encoding="utf-8") as file:
        records = json.load(file)

    if not records:
        raise ValueError("Input dataset is empty")

    source_ids = [
        record["source_id"]
        for record in records
    ]

    if len(source_ids) != len(set(source_ids)):
        raise ValueError("Duplicate input source IDs")

    for record in records:

        if record["crs"] != "EPSG:25832":
            raise ValueError(
                f"Incorrect CRS: {record['source_id']}"
            )

    return records


def connect_database():

    load_dotenv(BASE_DIR / ".env")

    db_uri = os.environ.get("DB_URI")

    if not db_uri:
        raise RuntimeError(
            "DB_URI environment variable is missing"
        )

    url = make_url(db_uri)

    if url.drivername not in (
        "postgresql", "postgresql+psycopg"
    ):
        raise RuntimeError(
            "A PostgreSQL DB_URI is required"
        )

    # Safety guard: local development only
    
    allowed_endpoints = {
        ("127.0.0.1", 5433),
        ("localhost", 5433),
        ("db", 5432)
    }

    if (
        (url.host, url.port) not in allowed_endpoints
        or url.database != "iris_dev"
        or url.username != "iris_user"
    ):
        raise RuntimeError(
            "This loader only permits the isolated "
            "local iris_dev database"
        )

        raise RuntimeError(
            "This loader only permits the isolated "
            "local iris_dev database"
        )

    return psycopg.connect(
        host=url.host,
        port=url.port,
        dbname=url.database,
        user=url.username,
        password=url.password,
        connect_timeout=10,
        application_name="TASK-CRE-35"
    )


def build_upsert():

    table = sql.Identifier(SCHEMA, TABLE)

    columns = sql.SQL(", ").join([
        sql.Identifier(column)
        for column in ALL_COLUMNS
    ])

    placeholders = [
        sql.Placeholder()
        for _ in ATTRIBUTE_COLUMNS + JSON_COLUMNS
    ]

    # Store geometry may be a point or polygon
    placeholders.append(
        sql.SQL("ST_GeomFromText(%s, 25832)")
    )

    # Normalize area geometries to MultiPolygon
    for _ in range(3):

        placeholders.append(
            sql.SQL(
                "ST_Multi(ST_GeomFromText(%s, 25832))"
            )
        )

    update_columns = [
        column
        for column in ALL_COLUMNS
        if column != "source_id"
    ]

    updates = sql.SQL(", ").join([

        sql.SQL("{} = EXCLUDED.{}").format(
            sql.Identifier(column),
            sql.Identifier(column)
        )

        for column in update_columns
    ])

    existing_values = sql.SQL(", ").join([

        sql.SQL("target.{}").format(
            sql.Identifier(column)
        )

        for column in update_columns
    ])

    incoming_values = sql.SQL(", ").join([

        sql.SQL("EXCLUDED.{}").format(
            sql.Identifier(column)
        )

        for column in update_columns
    ])

    return sql.SQL("""
        INSERT INTO {} AS target ({})
        VALUES ({})

        ON CONFLICT (source_id)
        DO UPDATE SET
            {},
            updated_at = CURRENT_TIMESTAMP

        WHERE ROW({})
        IS DISTINCT FROM ROW({})
    """).format(
        table,
        columns,
        sql.SQL(", ").join(placeholders),
        updates,
        existing_values,
        incoming_values
    )


def prepare_values(record):

    values = [
        record[column]
        for column in ATTRIBUTE_COLUMNS
    ]

    values.extend([
        Jsonb(record[column])
        for column in JSON_COLUMNS
    ])

    values.extend([
        record[field]
        for field in GEOMETRY_COLUMNS.values()
    ])

    return values


def main():

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s"
    )

    start = time.perf_counter()

    records = load_records()

    print("=== POSTGIS DATABASE LOADER ===")
    print(f"Input records: {len(records)}")

    counts = Counter({
        "inserted": 0,
        "updated": 0,
        "unchanged": 0,
        "failed": 0
    })

    failed_source_id = None

    try:

        with connect_database() as connection:

            with connection.cursor() as cursor:

                cursor.execute("""
                    SELECT
                        current_database(),
                        current_setting('server_version_num'),
                        PostGIS_Lib_Version()
                """)

                database, pg_version, postgis_version = (
                    cursor.fetchone()
                )

                if (
                    database != "iris_dev"
                    or int(pg_version) // 10000 != 16
                    or not postgis_version.startswith("3.4.")
                ):
                    raise RuntimeError(
                        "Unexpected database environment"
                    )

                print(f"Connected database: {database}")
                print(f"PostGIS version: {postgis_version}")

                # Prevent concurrent writes during this load
                cursor.execute("""
                    LOCK TABLE
                        iris_staging.commercial_poi_staging
                    IN SHARE ROW EXCLUSIVE MODE
                """)

                cursor.execute("""
                    SELECT source_id
                    FROM iris_staging.commercial_poi_staging
                """)

                existing_ids = {
                    row[0]
                    for row in cursor.fetchall()
                }

                rows_before = len(existing_ids)

                print(f"Rows before load: {rows_before}")

                upsert = build_upsert()

                for number, record in enumerate(
                    records, start=1
                ):

                    source_id = record["source_id"]
                    failed_source_id = source_id

                    cursor.execute(
                        upsert,
                        prepare_values(record)
                    )

                    if cursor.rowcount == 0:

                        counts["unchanged"] += 1

                    elif source_id in existing_ids:

                        counts["updated"] += 1

                    else:

                        counts["inserted"] += 1
                        existing_ids.add(source_id)

                    if number % 50 == 0:

                        logger.info(
                            "Processed %s/%s records",
                            number,
                            len(records)
                        )

                failed_source_id = None

                cursor.execute("""
                    SELECT
                        COUNT(*),
                        COUNT(DISTINCT source_id),
                        COUNT(*) FILTER (
                            WHERE ST_SRID(store_geometry)
                                <> 25832
                        ),
                        COUNT(*) FILTER (
                            WHERE NOT ST_IsValid(store_geometry)
                        )
                    FROM
                        iris_staging.commercial_poi_staging
                """)

                (
                    rows_after,
                    unique_ids,
                    invalid_srid,
                    invalid_geometries
                ) = cursor.fetchone()

                if (
                    rows_after != unique_ids
                    or invalid_srid != 0
                    or invalid_geometries != 0
                    or rows_after != (
                        rows_before + counts["inserted"]
                    )
                    or sum(counts.values()) != len(records)
                ):
                    raise RuntimeError(
                        "Database validation failed"
                    )

        # Connection context commits on success
        report = {
            "processed_records": len(records),
            "inserted": counts["inserted"],
            "updated": counts["updated"],
            "unchanged": counts["unchanged"],
            "failed": 0,
            "rows_before": rows_before,
            "rows_after": rows_after,
            "unique_source_ids": unique_ids,
            "incorrect_store_srid": invalid_srid,
            "invalid_store_geometries": invalid_geometries,
            "database": database,
            "schema": SCHEMA,
            "table": TABLE,
            "postgis_version": postgis_version,
            "transaction_committed": True,
            "execution_time_seconds": round(
                time.perf_counter() - start, 2
            )
        }

    except Exception as error:

        # Database changes are rolled back automatically
        logger.error(
            "Database load failed: %s",
            type(error).__name__
        )

        report = {
            "transaction_committed": False,
            "failed_source_id": failed_source_id,
            "error_type": type(error).__name__,
            "database_load_failed": True
        }

        with open(
            REPORT_FILE, "w", encoding="utf-8"
        ) as file:
            json.dump(report, file, indent=2)

        print("DATABASE LOAD FAILED")
        raise SystemExit(1)

    with open(
        REPORT_FILE, "w", encoding="utf-8"
    ) as file:
        json.dump(report, file, indent=2)

    print("\n=== DATABASE LOAD SUMMARY ===")
    print(json.dumps(report, indent=2))

    print(f"\nReport saved: {REPORT_FILE}")
    print("DATABASE LOAD COMPLETED")


if __name__ == "__main__":
    main()
