
import json
import math

from pathlib import Path
from collections import Counter
from shapely import from_wkt

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"


def load_json(filename):
    with open(
        OUTPUT_DIR / filename,
        encoding="utf-8"
    ) as file:
        return json.load(file)


def main():

    records = load_json("commercial_poi_final.json")

    original = load_json(
        "commercial_poi_germany.json"
    )

    locations = load_json(
        "commercial_poi_locations.json"
    )

    original_map = {
        r["source_id"]: r for r in original
    }

    record_map = {
        r["source_id"]: r for r in records
    }

    issues = []

    def check(condition, source_id, message):

        if not condition:
            issues.append({
                "source_id": source_id,
                "error": message
            })

    check(
        len(records) == len(record_map),
        "dataset",
        "Duplicate source identifiers"
    )

    check(
        set(record_map) == set(original_map),
        "dataset",
        "Original source records not preserved"
    )

    geometry_fields = [
        (
            "store_geometry_wkt",
            None
        ),
        (
            "roof_geometry_wkt",
            "roof_footprint_proxy_m2"
        ),
        (
            "parking_geometry_wkt",
            "parking_area_m2"
        ),
        (
            "estimated_parking_geometry_wkt",
            "estimated_parking_area_m2"
        )
    ]

    estimated_parking_ids = []

    for record in records:

        source_id = record["source_id"]

        check(
            record["crs"] == "EPSG:25832",
            source_id,
            "Incorrect CRS metadata"
        )

        # Verify all exported geometries
        for wkt_field, area_field in geometry_fields:

            wkt = record.get(wkt_field)

            area = (
                record.get(area_field)
                if area_field else None
            )

            if wkt is None:

                check(
                    area_field is not None and area is None,
                    source_id,
                    f"Missing geometry: {wkt_field}"
                )

                continue

            try:

                geometry = from_wkt(wkt)

                check(
                    geometry.is_valid
                    and not geometry.is_empty,
                    source_id,
                    f"Invalid geometry: {wkt_field}"
                )

                check(
                    all(
                        math.isfinite(v)
                        for v in geometry.bounds
                    ),
                    source_id,
                    f"Non-finite coordinates: {wkt_field}"
                )

                allowed = (
                    ("Polygon", "MultiPolygon")
                    if area_field
                    else ("Point", "Polygon", "MultiPolygon")
                )

                check(
                    geometry.geom_type in allowed,
                    source_id,
                    f"Unexpected geometry type: {wkt_field}"
                )

                if area_field:

                    check(
                        area is not None
                        and math.isfinite(area)
                        and area > 0
                        and abs(geometry.area - area) <= 0.01,
                        source_id,
                        f"Area mismatch: {area_field}"
                    )

            except Exception as error:

                issues.append({
                    "source_id": source_id,
                    "error": f"{wkt_field}: {error}"
                })

        # Confirm original measurements were preserved
        previous = original_map.get(source_id, {})

        for field in previous:

            check(
                record.get(field) == previous[field],
                source_id,
                f"Original field modified: {field}"
            )

        # Verify parking confidence classification
        measured = record["parking_area_m2"]
        estimated = record["estimated_parking_area_m2"]

        check(
            not (
                measured is not None
                and estimated is not None
            ),
            source_id,
            "Conflicting parking metrics"
        )

        if measured is not None:

            expected_confidence = "high_operator_match"

        elif estimated is not None:

            expected_confidence = "medium_spatial_candidate"

        else:

            expected_confidence = "unavailable"

        check(
            record["parking_confidence"]
            == expected_confidence,
            source_id,
            "Incorrect parking confidence"
        )

        estimated_parking_ids.extend(
            record["estimated_parking_source_ids"]
        )

        # Verify canonical location identifiers
        canonical_id = record["canonical_location_id"]

        canonical = record_map.get(canonical_id)

        check(
            canonical is not None,
            source_id,
            "Canonical location does not exist"
        )

        if canonical is not None:

            check(
                canonical["brand"] == record["brand"],
                source_id,
                "Canonical brand mismatch"
            )

            check(
                canonical["canonical_location_id"]
                == canonical_id
                and canonical["include_in_location_view"],
                source_id,
                "Invalid canonical location"
            )

        if not record["include_in_location_view"]:

            check(
                canonical_id != source_id
                and record["duplicate_status"]
                == "site_member_duplicate",
                source_id,
                "Invalid duplicate exclusion"
            )

            if canonical is not None:

                check(
                    source_id in canonical["related_source_ids"],
                    source_id,
                    "Missing canonical alias reference"
                )

    # Verify the provisional location dataset
    expected_locations = {
        r["source_id"]: r for r in records
        if r["include_in_location_view"]
    }

    actual_locations = {
        r["source_id"]: r for r in locations
    }

    check(
        expected_locations == actual_locations
        and len(locations) == len(actual_locations),
        "dataset",
        "Location dataset mismatch"
    )

    # Prevent repeated estimated parking assignments
    check(
        len(estimated_parking_ids)
        == len(set(estimated_parking_ids)),
        "dataset",
        "Estimated parking assigned to multiple records"
    )

    original_parking_ids = {
        parking_id
        for record in records
        for parking_id in record["parking_source_ids"]
    }

    check(
        not (
            set(estimated_parking_ids)
            & original_parking_ids
        ),
        "dataset",
        "Estimated parking overlaps original source IDs"
    )

    report = {
        "total_source_records": len(records),

        "unique_source_ids": len(record_map),

        "provisional_locations": len(locations),

        "roof_metrics_available": sum(
            r["roof_footprint_proxy_m2"] is not None
            for r in records
        ),

        "parking_confidence_counts": dict(Counter(
            r["parking_confidence"] for r in records
        )),

        "duplicate_status_counts": dict(Counter(
            r["duplicate_status"] for r in records
        )),

        "validation_issues": len(issues),

        "issues": issues,

        "passed": not issues
    }

    report_path = (
        OUTPUT_DIR / "submission_validation_report.json"
    )

    with open(
        report_path,
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(report, file, indent=2)

    print("=== SUBMISSION DATASET VALIDATION ===")
    print(json.dumps(report, indent=2))
    print(f"\nReport saved: {report_path}")

    if issues:
        print("VALIDATION FAILED")
        raise SystemExit(1)

    print("FINAL DATASET VALIDATION PASSED")


if __name__ == "__main__":
    main()
