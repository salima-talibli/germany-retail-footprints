
import json
from pathlib import Path

from geometry_utils import (
    osm_to_geometry,
    validate_geometry,
    project_geometry
)

DATA_DIR = Path(__file__).resolve().parent / "data"

# Load input datasets
with open(DATA_DIR / "export.json", encoding="utf-8") as file:
    stores = json.load(file)["elements"]

with open(DATA_DIR / "berlin_buildings_parking.json",
          encoding="utf-8") as file:
    nearby = json.load(file)["elements"]

# Prepare building geometries
buildings = []
skipped = 0

for element in nearby:

    tags = element.get("tags", {})

    if "building" not in tags:
        continue

    if tags["building"] == "no":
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

        buildings.append({
            "osm_id": f"{element['type']}/{element['id']}",
            "tags": tags,
            "geometry": geometry
        })

    except Exception as error:
        skipped += 1
        print(f"Skipped {element['id']}: {error}")

print(f"Valid building polygons: {len(buildings)}")
print(f"Skipped building records: {skipped}")

# Match stores with building footprints
for store in stores:

    name = store.get("tags", {}).get("name", "Unknown")

    store_geometry = project_geometry(
        validate_geometry(osm_to_geometry(store))
    )

    print(f"\n=== {name} ===")

    if store_geometry is None:
        print("Store geometry unavailable")
        continue

    matches = []

    for building in buildings:

        geom = building["geometry"]

        if store_geometry.geom_type == "Point":

            if geom.covers(store_geometry):
                matches.append(building)

        elif store_geometry.geom_type in ("Polygon", "MultiPolygon"):

            overlap = geom.intersection(store_geometry).area

            if overlap > 0:
                matches.append(building)

    print(f"Candidate buildings: {len(matches)}")

    for building in matches:
        print(f"Building ID: {building['osm_id']}")
        print(f"Building type: {building['tags']['building']}")
        print(f"Footprint area: {building['geometry'].area:.2f} m2")
        print("-" * 35)

    if not matches and buildings:

        nearest = min(
            buildings,
            key=lambda b: b["geometry"].distance(store_geometry)
        )

        distance = nearest["geometry"].distance(store_geometry)

        print("No direct building match found")
        print(f"Nearest building: {nearest['osm_id']}")
        print(f"Distance: {distance:.2f} m")
        print("Association requires verification")
