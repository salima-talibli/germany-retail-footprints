
import json
import pandas as pd

from pathlib import Path
from collections import Counter
from shapely import from_wkt

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"


def load_json(path):
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def main():

    records = load_json(
        OUTPUT_DIR / "commercial_poi_enhanced.json"
    )

    source = load_json(
        DATA_DIR / "germany_stores.json"
    )

    quality = load_json(
        OUTPUT_DIR / "data_quality_report.json"
    )

    print("=== PHYSICAL LOCATION DEDUPLICATION ===")

    record_map = {
        r["source_id"]: r
        for r in records
    }

    if len(record_map) != len(records):
        raise ValueError("Duplicate source identifiers")

    consolidated = []
    review_pairs = []
    aliases = {}

    # Initialize location-level metadata
    for record in records:

        record["canonical_location_id"] = (
            record["source_id"]
        )

        record["duplicate_status"] = (
            "requires_review"
            if record["potential_duplicate"]
            else "no_duplicate_detected"
        )

        record["include_in_location_view"] = True
        record["related_source_ids"] = []

    # Identify direct site-member duplicates
    for element in source["elements"]:

        tags = element.get("tags", {})

        if element["type"] != "relation":
            continue

        if tags.get("type") != "site":
            continue

        relation_id = f"osm/relation/{element['id']}"

        parent = record_map.get(relation_id)

        if parent is None:
            continue

        parent_geom = from_wkt(
            parent["store_geometry_wkt"]
        )

        for member in element.get("members", []):

            if member.get("type") != "way":
                continue

            member_id = f"osm/way/{member['ref']}"

            child = record_map.get(member_id)

            if child is None:
                continue

            if child["brand"] != parent["brand"]:
                continue

            if member_id in aliases:
                continue

            child_geom = from_wkt(
                child["store_geometry_wkt"]
            )

            if not parent_geom.intersects(child_geom):
                continue

            child["canonical_location_id"] = relation_id

            child["duplicate_status"] = (
                "site_member_duplicate"
            )

            child["include_in_location_view"] = False

            parent["duplicate_status"] = (
                "canonical_site_relation"
            )

            parent["related_source_ids"].append(
                member_id
            )

            aliases[member_id] = relation_id

            consolidated.append({
                "canonical_id": relation_id,
                "alias_id": member_id,
                "reason": "same_brand_direct_site_member"
            })

    # Preserve uncertain duplicate candidates
    for pair in quality["duplicate_candidates"]:

        first_id = f"osm/{pair['first_id']}"
        second_id = f"osm/{pair['second_id']}"

        if (
            aliases.get(first_id) == second_id
            or aliases.get(second_id) == first_id
        ):
            continue

        review_pairs.append(pair)

    # Keep all original OSM records for traceability
    location_records = [
        record for record in records
        if record["include_in_location_view"]
    ]

    report = {
        "original_osm_records": len(records),

        "preserved_source_records": len(records),

        "consolidated_alias_records": len(aliases),

        "provisional_location_records": len(
            location_records
        ),

        "remaining_duplicate_review_pairs": len(
            review_pairs
        ),

        "secondary_facility_candidates": sum(
            r["secondary_facility_candidate"]
            for r in records
        ),

        "duplicate_status_counts": dict(Counter(
            r["duplicate_status"] for r in records
        )),

        "consolidated_records": consolidated,

        "review_pairs": review_pairs
    }

    # Export full source-level dataset
    full_path = (
        OUTPUT_DIR / "commercial_poi_final.json"
    )

    with open(full_path, "w", encoding="utf-8") as file:
        json.dump(
            records,
            file,
            indent=2,
            ensure_ascii=False,
            allow_nan=False
        )

    pd.DataFrame(records).to_csv(
        OUTPUT_DIR / "commercial_poi_final.csv",
        index=False,
        encoding="utf-8-sig"
    )

    # Export provisional location-level view
    locations_path = (
        OUTPUT_DIR / "commercial_poi_locations.json"
    )

    with open(
        locations_path, "w", encoding="utf-8"
    ) as file:
        json.dump(
            location_records,
            file,
            indent=2,
            ensure_ascii=False,
            allow_nan=False
        )

    report_path = (
        OUTPUT_DIR / "deduplication_report.json"
    )

    with open(
        report_path, "w", encoding="utf-8"
    ) as file:
        json.dump(report, file, indent=2)

    print("\n=== DEDUPLICATION REPORT ===")
    print(json.dumps(report, indent=2))

    print(f"\nFull dataset: {full_path}")
    print(f"Location dataset: {locations_path}")
    print(f"Report: {report_path}")

    print("DEDUPLICATION COMPLETED")


if __name__ == "__main__":
    main()
