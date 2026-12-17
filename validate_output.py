
import json
import math

from pathlib import Path
from collections import Counter
from shapely import from_wkt

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"

INPUT_FILE = OUTPUT_DIR / "commercial_poi_germany.json"

with open(INPUT_FILE, encoding="utf-8") as file:
    records = json.load(file)

issues = []
source_ids = set()


def add_issue(source_id, message):

    issues.append({
        "source_id": source_id,
        "message": message
    })


def check_geometry(record, field, area_field=None):

    source_id = record["source_id"]
    wkt = record.get(field)

    if wkt is None:

        if area_field and record.get(area_field) is not None:
            add_issue(
                source_id,
                f"{area_field} exists without geometry"
            )

        elif area_field is None:
            add_issue(source_id, f"Missing {field}")

        return

    try:

        geom = from_wkt(wkt)

        if geom.is_empty or not geom.is_valid:
            raise ValueError("Empty or invalid geometry")

        if not all(math.isfinite(v) for v in geom.bounds):
            raise ValueError("Non-finite coordinates")

        allowed = (
            ("Polygon", "MultiPolygon")
            if area_field
            else ("Point", "Polygon", "MultiPolygon")
        )

        if geom.geom_type not in allowed:
            raise ValueError("Unexpected geometry type")

        if area_field:

            stored_area = record.get(area_field)

            if stored_area is None:
                raise ValueError("Missing area value")

            if not math.isfinite(stored_area) or stored_area <= 0:
                raise ValueError("Invalid area value")

            if abs(geom.area - stored_area) > 0.01:
                raise ValueError("Stored area differs from geometry")

    except Exception as error:

        add_issue(source_id, f"{field}: {error}")


for record in records:

    source_id = record["source_id"]

    if source_id in source_ids:
        add_issue(source_id, "Duplicate source ID")

    source_ids.add(source_id)

    if record.get("crs") != "EPSG:25832":
        add_issue(source_id, "Incorrect CRS metadata")

    if record.get("brand") not in ("toom", "hornbach"):
        add_issue(source_id, "Unexpected brand")

    check_geometry(record, "store_geometry_wkt")

    check_geometry(
        record,
        "roof_geometry_wkt",
        "roof_footprint_proxy_m2"
    )

    check_geometry(
        record,
        "parking_geometry_wkt",
        "parking_area_m2"
    )


summary = {
    "total_records": len(records),
    "unique_source_ids": len(source_ids),
    "validation_issues": len(issues),

    "brand_counts": dict(Counter(
        r["brand"] for r in records
    )),

    "missing_roof_records": [
        r["source_id"] for r in records
        if r["roof_footprint_proxy_m2"] is None
    ],

    "parking_coverage_by_brand": {
        brand: {
            "total": sum(
                r["brand"] == brand for r in records
            ),
            "available": sum(
                r["brand"] == brand
                and r["parking_area_m2"] is not None
                for r in records
            )
        }
        for brand in ("toom", "hornbach")
    },

    "duplicate_review_ids": [
        r["source_id"] for r in records
        if r["potential_duplicate"]
    ],

    "issues": issues
}

report_path = OUTPUT_DIR / "final_validation_report.json"

with open(report_path, "w", encoding="utf-8") as file:
    json.dump(summary, file, indent=2)

print("=== FINAL DATASET VALIDATION ===")
print(json.dumps(summary, indent=2))

print(f"\nReport saved: {report_path}")

if issues:
    print("VALIDATION FAILED")
    raise SystemExit(1)

print("VALIDATION PASSED")
