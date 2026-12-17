
import json
import time

from pathlib import Path

from geometry_utils import (
    osm_to_geometry,
    validate_geometry,
    project_geometry
)

from spatial_index import (
    prepare_features,
    SpatialIndex
)

from enrich_stores import (
    match_roofs,
    match_parking,
    area_m2,
    geometry_wkt
)

from scrape_stores import identify_brand


BASE_DIR = Path(__file__).resolve().parent
FIXTURE_DIR = BASE_DIR / "fixtures"
OUTPUT_DIR = BASE_DIR / "output"


def load_json(path):

    with open(path, encoding="utf-8") as file:
        return json.load(file)


def main():

    start = time.perf_counter()

    OUTPUT_DIR.mkdir(exist_ok=True)

    stores = load_json(
        FIXTURE_DIR / "berlin_stores.json"
    )["elements"]

    nearby = load_json(
        FIXTURE_DIR / "berlin_nearby.json"
    )["elements"]

    print("=== TASK-CRE-35 OFFLINE FIXTURE DEMO ===")
    print(f"Fixture stores: {len(stores)}")
    print(f"Source features: {len(nearby)}")

    buildings, parking_areas, issues = (
        prepare_features(nearby)
    )

    building_index = SpatialIndex(buildings)
    parking_index = SpatialIndex(parking_areas)

    results = []

    for store in stores:

        tags = store.get("tags", {})
        brand = identify_brand(tags)

        if not brand:
            raise ValueError("Unknown fixture brand")

        geometry = project_geometry(
            validate_geometry(
                osm_to_geometry(store)
            )
        )

        if geometry is None:
            raise ValueError("Missing fixture geometry")

        roof, roofs, roof_status = match_roofs(
            geometry,
            building_index
        )

        (
            parking,
            parking_matches,
            unverified,
            parking_status
        ) = match_parking(
            geometry,
            brand,
            parking_index
        )

        location = geometry.representative_point()

        record = {
            "source_id": (
                f"osm/{store['type']}/{store['id']}"
            ),
            "name": tags.get("name"),
            "brand": brand,
            "easting": round(location.x, 2),
            "northing": round(location.y, 2),
            "crs": "EPSG:25832",

            "store_geometry_wkt": geometry.wkt,

            "roof_footprint_proxy_m2": area_m2(roof),
            "roof_geometry_wkt": geometry_wkt(roof),
            "roof_status": roof_status,

            "parking_area_m2": area_m2(parking),
            "parking_geometry_wkt": geometry_wkt(parking),
            "parking_status": parking_status,

            "building_source_ids": sorted(
                r["osm_id"] for r in roofs
            ),

            "parking_source_ids": sorted(
                r["osm_id"] for r in parking_matches
            ),

            "unverified_parking_ids": sorted(
                r["osm_id"] for r in unverified
            ),

            "source": "OpenStreetMap",
            "source_license": "ODbL"
        }

        results.append(record)

        print(f"\nStore: {record['name']}")

        print(
            "Roof footprint proxy:",
            record["roof_footprint_proxy_m2"],
            "m²"
        )

        print(
            "Operator-matched parking:",
            record["parking_area_m2"],
            "m²"
        )

        print("Roof status:", roof_status)
        print("Parking status:", parking_status)

    report = {
        "mode": "offline_fixture",
        "source_features": len(nearby),
        "processed_stores": len(results),
        "valid_buildings": len(buildings),
        "valid_parking_polygons": len(parking_areas),
        "rejected_features": len(issues),
        "network_requests": 0,
        "database_writes": 0,
        "execution_time_seconds": round(
            time.perf_counter() - start, 2
        ),
        "success": True
    }

    with open(
        OUTPUT_DIR / "fixture_results.json",
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            results,
            file,
            indent=2,
            ensure_ascii=False,
            allow_nan=False
        )

    with open(
        OUTPUT_DIR / "fixture_report.json",
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(report, file, indent=2)

    print("\n=== FIXTURE SUMMARY ===")
    print(json.dumps(report, indent=2))

    print("\nOFFLINE FIXTURE DEMO COMPLETED")


if __name__ == "__main__":
    main()
