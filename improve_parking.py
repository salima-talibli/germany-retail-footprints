
import json
import pandas as pd

from pathlib import Path
from collections import Counter
from shapely import from_wkt
from shapely.ops import unary_union

from spatial_index import prepare_features, SpatialIndex
from enrich_stores import normalize_brand

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"

MAX_DISTANCE = 50
MIN_AREA = 300


def load_json(path):
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def main():

    records = load_json(
        OUTPUT_DIR / "commercial_poi_germany.json"
    )

    nearby = load_json(
        DATA_DIR / "germany_nearby.json"
    )

    if nearby.get("complete") is not True:
        raise ValueError("Incomplete nationwide data")

    print("=== PARKING COVERAGE IMPROVEMENT ===")
    print("Preparing parking polygons...")

    parking_elements = [
        e for e in nearby["elements"]
        if e.get("tags", {}).get("amenity") == "parking"
    ]

    _, parking_areas, issues = prepare_features(
        parking_elements
    )

    parking_index = SpatialIndex(parking_areas)

    store_features = [
        {
            "source_id": record["source_id"],
            "geometry": from_wkt(
                record["store_geometry_wkt"]
            )
        }
        for record in records
    ]

    store_index = SpatialIndex(store_features)

    # Preserve already associated parking IDs
    assigned_ids = {
        parking_id
        for record in records
        for parking_id in record["parking_source_ids"]
    }

    for record in records:

        record["estimated_parking_area_m2"] = None
        record["estimated_parking_geometry_wkt"] = None
        record["estimated_parking_source_ids"] = []
        record["parking_confidence"] = "unavailable"

        # Keep existing operator-matched results
        if record["parking_area_m2"] is not None:

            record["parking_confidence"] = (
                "high_operator_match"
            )

            continue

        store_geom = from_wkt(
            record["store_geometry_wkt"]
        )

        candidates = parking_index.nearby(
            store_geom,
            MAX_DISTANCE
        )

        accepted = []

        for parking in candidates:

            tags = parking["tags"]
            geom = parking["geometry"]

            if parking["osm_id"] in assigned_ids:
                continue

            if tags.get("parking") != "surface":
                continue

            if tags.get("access") != "customers":
                continue

            if geom.area < MIN_AREA:
                continue

            evidence = [
                tags.get(key)
                for key in ("operator", "brand")
                if tags.get(key)
            ]

            if any(
                normalize_brand(value) != record["brand"]
                for value in evidence
            ):
                continue

            distance = geom.distance(store_geom)

            competing_stores = store_index.nearby(
                geom,
                MAX_DISTANCE
            )

            competing = any(
                other["source_id"] != record["source_id"]
                and other["geometry"].distance(geom)
                    <= distance + 0.01
                for other in competing_stores
            )

            if competing:
                continue

            accepted.append(parking)

        if accepted:

            combined = unary_union([
                p["geometry"] for p in accepted
            ])

            if (
                combined.is_empty
                or not combined.is_valid
                or combined.geom_type not in (
                    "Polygon", "MultiPolygon"
                )
            ):
                continue

            record["estimated_parking_area_m2"] = round(
                combined.area, 2
            )

            record["estimated_parking_geometry_wkt"] = (
                combined.wkt
            )

            record["estimated_parking_source_ids"] = sorted(
                p["osm_id"] for p in accepted
            )

            record["parking_confidence"] = (
                "medium_spatial_candidate"
            )

    confidence_counts = dict(Counter(
        r["parking_confidence"]
        for r in records
    ))

    report = {
        "total_records": len(records),

        "original_parking_metrics": sum(
            r["parking_area_m2"] is not None
            for r in records
        ),

        "additional_estimated_metrics": sum(
            r["estimated_parking_area_m2"] is not None
            for r in records
        ),

        "confidence_counts": confidence_counts,

        "coverage_by_brand": {
            brand: dict(Counter(
                r["parking_confidence"]
                for r in records
                if r["brand"] == brand
            ))
            for brand in ("toom", "hornbach")
        },

        "maximum_distance_m": MAX_DISTANCE,
        "minimum_area_m2": MIN_AREA,

        "rejected_parking_features": len(issues)
    }

    json_path = (
        OUTPUT_DIR / "commercial_poi_enhanced.json"
    )

    csv_path = (
        OUTPUT_DIR / "commercial_poi_enhanced.csv"
    )

    report_path = (
        OUTPUT_DIR / "parking_quality_report.json"
    )

    with open(json_path, "w", encoding="utf-8") as file:

        json.dump(
            records,
            file,
            indent=2,
            ensure_ascii=False,
            allow_nan=False
        )

    pd.DataFrame(records).to_csv(
        csv_path,
        index=False,
        encoding="utf-8-sig"
    )

    with open(report_path, "w", encoding="utf-8") as file:
        json.dump(report, file, indent=2)

    print("\n=== PARKING QUALITY REPORT ===")
    print(json.dumps(report, indent=2))

    print(f"\nJSON saved: {json_path}")
    print(f"CSV saved: {csv_path}")
    print(f"Report saved: {report_path}")

    print("PARKING IMPROVEMENT COMPLETED")


if __name__ == "__main__":
    main()
