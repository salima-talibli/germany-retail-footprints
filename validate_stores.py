
import json
from pathlib import Path
from collections import Counter

from scrape_stores import identify_brand

from geometry_utils import (
    osm_to_geometry,
    validate_geometry,
    project_geometry
)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"

OUTPUT_DIR.mkdir(exist_ok=True)

DUPLICATE_DISTANCE = 100

ADDRESS_FIELDS = [
    "addr:city",
    "addr:street",
    "addr:housenumber",
    "addr:postcode"
]

with open(
    DATA_DIR / "germany_stores.json",
    encoding="utf-8"
) as file:
    data = json.load(file)

stores = data["elements"]

valid_stores = []
geometry_issues = []
missing_addresses = []
duplicate_candidates = []
facility_candidates = []

for store in stores:

    tags = store.get("tags", {})
    brand = identify_brand(tags)
    source_id = f"{store['type']}/{store['id']}"

    # Check address completeness
    missing = [
        field for field in ADDRESS_FIELDS
        if not tags.get(field)
    ]

    if missing:
        missing_addresses.append({
            "source_id": source_id,
            "brand": brand,
            "missing_fields": missing
        })

    # Identify possible secondary facilities
    description = " ".join([
        tags.get("name", ""),
        tags.get("branch", "")
    ]).casefold()

    keywords = [
        "drive in",
        "drive-in",
        "baustoff",
        "abholzentrum"
    ]

    if any(word in description for word in keywords):
        facility_candidates.append({
            "source_id": source_id,
            "name": tags.get("name"),
            "branch": tags.get("branch"),
            "brand": brand
        })

    # Validate and project geometry
    try:
        geometry = project_geometry(
            validate_geometry(osm_to_geometry(store))
        )

        if geometry is None:
            raise ValueError(
                "Unsupported or unavailable geometry"
            )

        valid_stores.append({
            "source_id": source_id,
            "brand": brand,
            "geometry": geometry,
            "tags": tags
        })

    except Exception as error:
        geometry_issues.append({
            "source_id": source_id,
            "brand": brand,
            "relation_type": tags.get("type"),
            "error": str(error)
        })

# Identify nearby same-brand records
for i, first in enumerate(valid_stores):

    for second in valid_stores[i + 1:]:

        if first["brand"] != second["brand"]:
            continue

        distance = first["geometry"].distance(
            second["geometry"]
        )

        if distance <= DUPLICATE_DISTANCE:

            duplicate_candidates.append({
                "first_id": first["source_id"],
                "second_id": second["source_id"],
                "brand": first["brand"],
                "distance_m": round(distance, 2),
                "first_name": first["tags"].get("name"),
                "second_name": second["tags"].get("name"),
                "status": "requires_review"
            })

# Create quality assessment report
report = {
    "total_records": len(stores),

    "unique_osm_ids": len({
        (s["type"], s["id"]) for s in stores
    }),

    "brand_counts": dict(Counter(
        identify_brand(s.get("tags", {}))
        for s in stores
    )),

    "valid_geometries": len(valid_stores),

    "geometry_issue_count": len(geometry_issues),

    "complete_addresses": (
        len(stores) - len(missing_addresses)
    ),

    "incomplete_addresses": len(missing_addresses),

    "missing_field_counts": {
        field: sum(
            not s.get("tags", {}).get(field)
            for s in stores
        )
        for field in ADDRESS_FIELDS
    },

    "duplicate_candidate_count": len(
        duplicate_candidates
    ),

    "facility_candidate_count": len(
        facility_candidates
    ),

    "geometry_issues": geometry_issues,
    "missing_addresses": missing_addresses,
    "duplicate_candidates": duplicate_candidates,
    "facility_candidates": facility_candidates
}

report_path = OUTPUT_DIR / "data_quality_report.json"

with open(report_path, "w", encoding="utf-8") as file:
    json.dump(
        report,
        file,
        indent=2,
        ensure_ascii=False
    )

print("=== DATA QUALITY REPORT ===")
print(f"Total records: {len(stores)}")
print(f"Unique OSM IDs: {report['unique_osm_ids']}")
print(f"Valid geometries: {len(valid_stores)}")
print(f"Geometry issues: {len(geometry_issues)}")

print(
    f"Complete addresses: "
    f"{report['complete_addresses']}"
)

print(
    f"Incomplete addresses: "
    f"{len(missing_addresses)}"
)

print(
    f"Potential duplicate pairs: "
    f"{len(duplicate_candidates)}"
)

print(
    f"Secondary facility candidates: "
    f"{len(facility_candidates)}"
)

print("\n=== GEOMETRY ISSUES ===")

for issue in geometry_issues:
    print(issue)

print("\n=== POTENTIAL DUPLICATES ===")

for candidate in duplicate_candidates:
    print(candidate)

print(f"\nQuality report saved: {report_path}")
print("DATA QUALITY ASSESSMENT COMPLETED")
