
import json
import pandas as pd

from pathlib import Path
from shapely.ops import unary_union

from geometry_utils import (
    osm_to_geometry,
    validate_geometry,
    project_geometry,
    TARGET_CRS
)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"

OUTPUT_DIR.mkdir(exist_ok=True)

SEARCH_RADIUS = 250

# Load source datasets
with open(DATA_DIR / "export.json", encoding="utf-8") as file:
    store_data = json.load(file)

with open(
    DATA_DIR / "berlin_buildings_parking.json",
    encoding="utf-8"
) as file:
    nearby_data = json.load(file)

stores = store_data["elements"]
nearby = nearby_data["elements"]

buildings = []
parking_areas = []
failed = 0


def normalize_brand(value):
    """Normalize known target brand names."""

    value = str(value or "").strip().casefold()

    if value in ("hornbach", "hornbach baumarkt"):
        return "hornbach"

    if value in ("toom", "toom baumarkt"):
        return "toom"

    return None


# Prepare spatial features
for element in nearby:

    tags = element.get("tags", {})

    is_building = tags.get("building") not in (None, "no")
    is_parking = tags.get("amenity") == "parking"

    if not is_building and not is_parking:
        continue

    try:
        geom = project_geometry(
            validate_geometry(osm_to_geometry(element))
        )

        if geom is None or geom.geom_type not in (
            "Polygon", "MultiPolygon"
        ):
            raise ValueError("Polygon geometry unavailable")

        feature = {
            "osm_id": f"{element['type']}/{element['id']}",
            "geometry": geom,
            "tags": tags
        }

        if is_building:
            buildings.append(feature)

        if is_parking:
            parking_areas.append(feature)

    except Exception as error:
        failed += 1
        print(f"Skipped {element['id']}: {error}")


results = []

# Process each store
for store in stores:

    tags = store.get("tags", {})
    name = tags.get("name", "Unknown")

    brand = (
        normalize_brand(tags.get("brand"))
        or normalize_brand(name)
    )

    store_geom = project_geometry(
        validate_geometry(osm_to_geometry(store))
    )

    if store_geom is None:
        failed += 1
        continue

    # Building association
    matched_buildings = []

    for building in buildings:

        geom = building["geometry"]

        if store_geom.geom_type == "Point":
            matched = geom.covers(store_geom)
        else:
            matched = geom.intersection(store_geom).area > 0

        if matched:
            matched_buildings.append(building)

    roof_area = None

    if matched_buildings:
        roof_area = unary_union([
            b["geometry"] for b in matched_buildings
        ]).area

    # Detect shared shopping centre footprints
    shared_building = any(
        b["tags"].get("shop") == "mall"
        for b in matched_buildings
    )

    if not matched_buildings:
        roof_status = "unavailable"
    elif shared_building:
        roof_status = "shared_building_footprint"
    else:
        roof_status = "spatial_candidate"

    # Parking association
    matched_parking = []
    unverified_parking = []

    for parking in parking_areas:

        geom = parking["geometry"]
        ptags = parking["tags"]

        if geom.distance(store_geom) > SEARCH_RADIUS:
            continue

        if ptags.get("parking") != "surface":
            continue

        if ptags.get("access") in ("private", "no"):
            continue

        operator = ptags.get("operator")
        parking_brand = ptags.get("brand")

        evidence = [
            value for value in (operator, parking_brand)
            if value
        ]

        # Do not accept contradictory operator evidence
        conflicting = any(
            normalize_brand(value) != brand
            for value in evidence
        )

        if conflicting:
            continue

        if brand and evidence:
            matched_parking.append(parking)

        else:
            unverified_parking.append(parking)

    parking_area = None

    if matched_parking:
        parking_area = unary_union([
            p["geometry"] for p in matched_parking
        ]).area

    # Prepare structured output
    location = store_geom.representative_point()

    record = {
        "source_id": f"osm/{store['type']}/{store['id']}",
        "name": name,
        "brand": brand,
        "city": tags.get("addr:city"),
        "postcode": tags.get("addr:postcode"),
        "street": tags.get("addr:street"),
        "house_number": tags.get("addr:housenumber"),
        "easting": round(location.x, 2),
        "northing": round(location.y, 2),
        "crs": TARGET_CRS,

        "roof_footprint_proxy_m2": (
            round(roof_area, 2)
            if roof_area is not None else None
        ),

        "roof_status": roof_status,

        "parking_area_m2": (
            round(parking_area, 2)
            if parking_area is not None else None
        ),

        "parking_status": (
            "operator_or_brand_match"
            if matched_parking else "unverified"
        ),

        "building_source_ids": [
            b["osm_id"] for b in matched_buildings
        ],

        "parking_source_ids": [
            p["osm_id"] for p in matched_parking
        ],

        "unverified_parking_ids": [
            p["osm_id"] for p in unverified_parking
        ],

        "store_geometry_wkt": store_geom.wkt,
        "source": "OpenStreetMap / Overpass API",
        "source_license": "ODbL",

        "store_data_timestamp": store_data.get(
            "osm3s", {}
        ).get("timestamp_osm_base"),

        "nearby_data_timestamp": nearby_data.get(
            "osm3s", {}
        ).get("timestamp_osm_base")
    }

    results.append(record)


# Export JSON
json_path = OUTPUT_DIR / "commercial_poi_sample.json"

with open(json_path, "w", encoding="utf-8") as file:
    json.dump(
        results,
        file,
        indent=2,
        ensure_ascii=False,
        allow_nan=False
    )

# Export CSV
df = pd.DataFrame(results)

csv_path = OUTPUT_DIR / "commercial_poi_sample.csv"

df.to_csv(csv_path, index=False, encoding="utf-8-sig")

# Display processing summary
print("\n=== FINAL SAMPLE METRICS ===")

print(df[[
    "name",
    "roof_footprint_proxy_m2",
    "parking_area_m2",
    "roof_status",
    "parking_status"
]].to_string(index=False))

print("\n=== EXPORT SUMMARY ===")
print(f"Processed stores: {len(results)}")
print(f"Failed records: {failed}")
print(f"JSON saved: {json_path}")
print(f"CSV saved: {csv_path}")
