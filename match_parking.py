
import json
from pathlib import Path

from geometry_utils import (
    osm_to_geometry,
    validate_geometry,
    project_geometry
)

DATA_DIR = Path(__file__).resolve().parent / "data"

SEARCH_RADIUS = 250

# Load input data
with open(DATA_DIR / "export.json", encoding="utf-8") as file:
    stores = json.load(file)["elements"]

with open(DATA_DIR / "berlin_buildings_parking.json",
          encoding="utf-8") as file:
    nearby = json.load(file)["elements"]

# Prepare parking polygons
parking_areas = []
skipped = 0

for element in nearby:

    tags = element.get("tags", {})

    if tags.get("amenity") != "parking":
        continue

    try:
        geometry = validate_geometry(
            osm_to_geometry(element)
        )

        if geometry is None:
            skipped += 1
            continue

        geometry = project_geometry(geometry)

        if (
            geometry.geom_type not in ("Polygon", "MultiPolygon")
            or geometry.is_empty
            or not geometry.is_valid
        ):
            skipped += 1
            continue

        parking_areas.append({
            "osm_id": f"{element['type']}/{element['id']}",
            "tags": tags,
            "geometry": geometry
        })

    except Exception as error:
        skipped += 1
        print(f"Skipped {element['id']}: {error}")

print("=== PARKING PROCESSING SUMMARY ===")
print(f"Valid parking polygons: {len(parking_areas)}")
print(f"Skipped parking records: {skipped}")

# Identify parking candidates for each store
for store in stores:

    name = store.get("tags", {}).get("name", "Unknown")

    store_geometry = project_geometry(
        validate_geometry(osm_to_geometry(store))
    )

    print(f"\n=== {name} ===")

    if store_geometry is None:
        print("Store geometry unavailable")
        continue

    candidates = []

    for parking in parking_areas:

        geom = parking["geometry"]
        distance = geom.distance(store_geometry)

        if distance > SEARCH_RADIUS:
            continue

        tags = parking["tags"]

        if tags.get("parking") == "street_side":
            continue

        overlap = geom.intersection(store_geometry).area

        candidates.append({
            "osm_id": parking["osm_id"],
            "area": geom.area,
            "distance": distance,
            "overlap": overlap,
            "access": tags.get("access", "unknown"),
            "parking_type": tags.get("parking", "unknown"),
            "operator": tags.get("operator", "unknown")
        })

    candidates.sort(key=lambda p: p["distance"])

    print(f"Parking candidates: {len(candidates)}")

    for parking in candidates[:5]:

        print(f"Parking ID: {parking['osm_id']}")
        print(f"Area: {parking['area']:.2f} m2")
        print(f"Distance: {parking['distance']:.2f} m")
        print(f"Overlap: {parking['overlap']:.2f} m2")
        print(f"Access: {parking['access']}")
        print(f"Parking type: {parking['parking_type']}")
        print(f"Operator: {parking['operator']}")
        print("-" * 35)
