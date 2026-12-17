
import json
import time
import logging
import pandas as pd

from pathlib import Path
from collections import Counter
from shapely.ops import unary_union

from geometry_utils import (
    osm_to_geometry,
    validate_geometry,
    project_geometry,
    TARGET_CRS
)

from spatial_index import (
    prepare_features,
    SpatialIndex
)

from scrape_stores import identify_brand

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"

SEARCH_RADIUS = 250

logger = logging.getLogger(__name__)


def load_json(path):

    with open(path, encoding="utf-8") as file:
        return json.load(file)


def combine_geometries(features):
    """Combine polygons without double-counting."""

    if not features:
        return None

    geometry = unary_union([
        feature["geometry"]
        for feature in features
    ])

    geometry = validate_geometry(geometry)

    if geometry is None or geometry.geom_type not in (
        "Polygon", "MultiPolygon"
    ):
        raise ValueError("Invalid combined geometry")

    return geometry


def area_m2(geometry):

    if geometry is None:
        return None

    return round(geometry.area, 2)


def geometry_wkt(geometry):

    if geometry is None:
        return None

    return geometry.wkt


def normalize_brand(value):

    value = str(value or "").strip().casefold()

    if value == "hornbach" or value.startswith("hornbach "):
        return "hornbach"

    if value == "toom" or value.startswith("toom "):
        return "toom"

    return None



def match_roofs(store_geometry, building_index):

    candidates = building_index.intersecting(
        store_geometry
    )

    matched = []
    weak_overlap = False

    # Preliminary spatial quality thresholds
    min_overlap_area = 1.0
    min_overlap_ratio = 0.01

    for building in candidates:

        geometry = building["geometry"]

        if store_geometry.geom_type == "Point":

            if geometry.covers(store_geometry):
                matched.append(building)

        else:

            overlap_area = geometry.intersection(
                store_geometry
            ).area

            if overlap_area <= 0:
                continue

            overlap_ratio = (
                overlap_area / geometry.area
            )

            matched.append(building)

            if (
                overlap_area < min_overlap_area
                or overlap_ratio < min_overlap_ratio
            ):
                weak_overlap = True

    combined = combine_geometries(matched)

    shared = any(
        b["tags"].get("shop") == "mall"
        or b["tags"].get("building") == "mall"
        for b in matched
    )

    if not matched:
        status = "unavailable"

    elif shared and weak_overlap:
        status = "shared_building_weak_overlap_review"

    elif shared:
        status = "shared_building_footprint"

    elif weak_overlap:
        status = "weak_overlap_requires_review"

    else:
        status = "spatial_candidate"

    return combined, matched, status

def match_parking(store_geometry, brand, parking_index):

    candidates = parking_index.nearby(
        store_geometry,
        SEARCH_RADIUS
    )

    matched = []
    unverified = []

    for parking in candidates:

        tags = parking["tags"]

        if tags.get("parking") != "surface":
            continue

        if tags.get("access") in ("private", "no"):
            continue

        evidence = [
            value for value in (
                tags.get("operator"),
                tags.get("brand")
            )
            if value
        ]

        if evidence:

            if brand and all(
                normalize_brand(value) == brand
                for value in evidence
            ):
                matched.append(parking)

        else:
            unverified.append(parking)

    combined = combine_geometries(matched)

    status = (
        "operator_or_brand_match"
        if matched else "unverified"
    )

    return combined, matched, unverified, status


def main():

    start = time.perf_counter()

    OUTPUT_DIR.mkdir(exist_ok=True)

    print("=== NATIONWIDE SPATIAL ENRICHMENT ===")

    store_data = load_json(
        DATA_DIR / "germany_stores.json"
    )

    nearby_data = load_json(
        DATA_DIR / "germany_nearby.json"
    )

    quality = load_json(
        OUTPUT_DIR / "data_quality_report.json"
    )

    stores = store_data["elements"]

    if nearby_data.get("complete") is not True:
        raise ValueError("Incomplete nationwide source data")

    timestamp = store_data["osm3s"]["timestamp_osm_base"]

    if nearby_data.get("requested_snapshot") != timestamp:
        raise ValueError("Source snapshot mismatch")

    if nearby_data.get("processed_stores") != len(stores):
        raise ValueError("Incomplete store coverage")

    duplicate_ids = set()

    for pair in quality["duplicate_candidates"]:

        duplicate_ids.add(pair["first_id"])
        duplicate_ids.add(pair["second_id"])

    facility_ids = {
        item["source_id"]
        for item in quality["facility_candidates"]
    }

    print("Preparing spatial features...")

    buildings, parking_areas, issues = prepare_features(
        nearby_data["elements"]
    )

    building_index = SpatialIndex(buildings)
    parking_index = SpatialIndex(parking_areas)

    results = []
    failures = []

    for number, store in enumerate(stores, start=1):

        tags = store.get("tags", {})

        osm_id = f"{store['type']}/{store['id']}"

        try:

            brand = identify_brand(tags)

            if not brand:
                raise ValueError("Unknown target brand")

            store_geometry = project_geometry(
                validate_geometry(
                    osm_to_geometry(store)
                )
            )

            if store_geometry is None:
                raise ValueError("Store geometry unavailable")

            roof_geometry, roofs, roof_status = match_roofs(
                store_geometry,
                building_index
            )

            (
                parking_geometry,
                parking,
                unverified,
                parking_status
            ) = match_parking(
                store_geometry,
                brand,
                parking_index
            )

            location = store_geometry.representative_point()

            record = {
                "source_id": f"osm/{osm_id}",
                "name": tags.get("name"),
                "brand": brand,

                "city": tags.get("addr:city"),
                "postcode": tags.get("addr:postcode"),
                "street": tags.get("addr:street"),
                "house_number": tags.get("addr:housenumber"),

                "easting": round(location.x, 2),
                "northing": round(location.y, 2),
                "crs": TARGET_CRS,

                "store_geometry_type": store_geometry.geom_type,
                "store_geometry_wkt": store_geometry.wkt,

                "roof_footprint_proxy_m2": area_m2(
                    roof_geometry
                ),

                "roof_geometry_wkt": geometry_wkt(
                    roof_geometry
                ),

                "roof_status": roof_status,
                "matched_buildings": len(roofs),

                "building_source_ids": sorted(
                    b["osm_id"] for b in roofs
                ),

                "parking_area_m2": area_m2(
                    parking_geometry
                ),

                "parking_geometry_wkt": geometry_wkt(
                    parking_geometry
                ),

                "parking_status": parking_status,
                "matched_parking": len(parking),

                "parking_source_ids": sorted(
                    p["osm_id"] for p in parking
                ),

                "unverified_parking_ids": sorted(
                    p["osm_id"] for p in unverified
                ),

                "potential_duplicate": osm_id in duplicate_ids,

                "secondary_facility_candidate": (
                    osm_id in facility_ids
                ),

                "source": "OpenStreetMap / Overpass API",
                "source_license": "ODbL",
                "requested_snapshot": timestamp
            }

            results.append(record)

        except Exception as error:

            failures.append({
                "source_id": osm_id,
                "error": str(error)
            })

            logger.error(
                "Failed store %s: %s",
                osm_id,
                error
            )

        if number % 50 == 0 or number == len(stores):

            print(
                f"Processed {number}/{len(stores)} stores"
            )

    # Export results
    json_path = OUTPUT_DIR / "commercial_poi_germany.json"
    csv_path = OUTPUT_DIR / "commercial_poi_germany.csv"

    if failures:
        json_path = OUTPUT_DIR / "commercial_poi_germany_partial.json"
        csv_path = OUTPUT_DIR / "commercial_poi_germany_partial.csv"

    with open(json_path, "w", encoding="utf-8") as file:

        json.dump(
            results,
            file,
            indent=2,
            ensure_ascii=False,
            allow_nan=False
        )

    df = pd.DataFrame(results)

    df.to_csv(
        csv_path,
        index=False,
        encoding="utf-8-sig"
    )

    summary = {
        "source_stores": len(stores),
        "processed_stores": len(results),
        "failed_stores": len(failures),
        "rejected_source_features": len(issues),

        "roof_metrics_available": sum(
            r["roof_footprint_proxy_m2"] is not None
            for r in results
        ),

        "parking_metrics_available": sum(
            r["parking_area_m2"] is not None
            for r in results
        ),

        "roof_status_counts": dict(Counter(
            r["roof_status"] for r in results
        )),

        "parking_status_counts": dict(Counter(
            r["parking_status"] for r in results
        )),

        "potential_duplicate_records": sum(
            r["potential_duplicate"] for r in results
        ),

        "secondary_facility_candidates": sum(
            r["secondary_facility_candidate"]
            for r in results
        ),

        "brand_counts": dict(Counter(
            r["brand"] for r in results
        )),

        "requested_snapshot": timestamp,
        "complete": not failures,
        "failures": failures
    }

    report_path = OUTPUT_DIR / "enrichment_report.json"

    with open(report_path, "w", encoding="utf-8") as file:
        json.dump(summary, file, indent=2)

    print("\n=== ENRICHMENT SUMMARY ===")
    print(json.dumps(summary, indent=2))

    elapsed = time.perf_counter() - start

    print(f"\nExecution time: {elapsed:.2f} seconds")
    print(f"JSON saved: {json_path}")
    print(f"CSV saved: {csv_path}")
    print(f"Report saved: {report_path}")

    if failures:
        raise SystemExit(1)

    print("NATIONWIDE ENRICHMENT COMPLETED")


if __name__ == "__main__":
    main()
