
import json
from pathlib import Path

from geometry_utils import (
    osm_to_geometry,
    validate_geometry,
    project_geometry,
    TARGET_CRS
)

DATA_DIR = Path(__file__).resolve().parent / "data"

with open(DATA_DIR / "export.json", encoding="utf-8") as file:
    stores = json.load(file)["elements"]

print("=== GEOMETRY VALIDATION ===")
print(f"Target CRS: {TARGET_CRS}")

processed = 0
failed = 0

for store in stores:

    tags = store.get("tags", {})
    name = tags.get("name", "Unknown")

    print(f"\nStore: {name}")
    print(f"OSM ID: {store['type']}/{store['id']}")

    try:
        geometry = osm_to_geometry(store)
        geometry = validate_geometry(geometry)

        if geometry is None:
            raise ValueError("Missing or invalid geometry")

        projected = project_geometry(geometry)

        if projected.is_empty or not projected.is_valid:
            raise ValueError("Invalid projected geometry")

        print(f"Geometry type: {projected.geom_type}")
        print(f"Valid geometry: {projected.is_valid}")

        if projected.geom_type in ("Polygon", "MultiPolygon"):
            print(f"Mapped area: {projected.area:.2f} m2")
        else:
            print("Mapped area: unavailable")

        location = projected.representative_point()

        print(f"Easting: {location.x:.2f} m")
        print(f"Northing: {location.y:.2f} m")

        processed += 1

    except Exception as error:
        failed += 1
        print(f"ERROR: {error}")

print("\n=== PROCESSING SUMMARY ===")
print(f"Processed successfully: {processed}")
print(f"Failed: {failed}")
