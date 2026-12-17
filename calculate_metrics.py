
import json
from pathlib import Path
from shapely.ops import unary_union

from geometry_utils import (
    osm_to_geometry,
    validate_geometry,
    project_geometry
)

DATA_DIR = Path(__file__).resolve().parent / "data"

# Load datasets
with open(DATA_DIR / "export.json", encoding="utf-8") as file:
    stores = json.load(file)["elements"]

with open(DATA_DIR / "berlin_buildings_parking.json",
          encoding="utf-8") as file:
    nearby = json.load(file)["elements"]

# Prepare building polygons
buildings = []

for element in nearby:

    tags = element.get("tags", {})

    if tags.get("building") in (None, "no"):
        continue

    try:
        geometry = project_geometry(
            validate_geometry(osm_to_geometry(element))
        )

        if geometry is None:
            continue

        if geometry.geom_type not in (
            "Polygon", "MultiPolygon"
        ):
            continue

        buildings.append({
            "osm_id": f"{element['type']}/{element['id']}",
            "tags": tags,
            "geometry": geometry
        })

    except Exception as error:
        print(f"ERROR {element['id']}: {error}")

# Calculate building footprint metrics
for store in stores:

    name = store.get("tags", {}).get("name", "Unknown")

    print(f"\n=== {name} ===")

    store_geom = project_geometry(
        validate_geometry(osm_to_geometry(store))
    )

    if store_geom is None:
        print("Store geometry unavailable")
        continue

    matched = []
    retail = []
    additional_roofs = []
    source_ids = []

    for building in buildings:

        geom = building["geometry"]
        tags = building["tags"]

        if store_geom.geom_type == "Point":
            is_match = geom.covers(store_geom)
        else:
            is_match = (
                geom.intersection(store_geom).area > 0
            )

        if not is_match:
            continue

        matched.append(geom)
        source_ids.append(building["osm_id"])

        if tags.get("building") == "retail":
            retail.append(geom)

        if tags.get("building") == "roof":
            additional_roofs.append(geom)

    if not matched:
        print("Roof footprint estimate: unavailable")
        continue

    # Compare simple addition and geometric union
    summed_area = sum(g.area for g in matched)

    combined_geometry = unary_union(matched)
    combined_area = combined_geometry.area

    retail_area = (
        unary_union(retail).area if retail else 0
    )

    additional_roof_area = (
        unary_union(additional_roofs).area
        if additional_roofs else 0
    )

    overlap_area = summed_area - combined_area

    print(f"Matched buildings: {len(matched)}")
    print(f"Retail footprint: {retail_area:.2f} m2")
    print(
        f"Additional roof footprint: "
        f"{additional_roof_area:.2f} m2"
    )
    print(f"Simple sum: {summed_area:.2f} m2")
    print(f"Combined footprint: {combined_area:.2f} m2")
    print(f"Double-counted area removed: {overlap_area:.2f} m2")
    print(f"Union valid: {combined_geometry.is_valid}")

    print("\nSource OSM IDs:")

    for osm_id in source_ids:
        print(osm_id)

    if store_geom.geom_type == "Point":
        print("Status: associated building footprint")
        print("Exclusive store roof area not verified")
    else:
        print("Status: spatially matched footprint estimate")
