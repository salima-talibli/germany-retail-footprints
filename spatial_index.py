
import json
import logging
import time

from pathlib import Path
from collections import Counter
from shapely.strtree import STRtree

from geometry_utils import (
    osm_to_geometry,
    validate_geometry,
    project_geometry
)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"

logger = logging.getLogger(__name__)


def prepare_features(elements):
    """Validate and project buildings and parking areas."""

    buildings = []
    parking_areas = []
    issues = []

    for element in elements:

        tags = element.get("tags", {})

        is_building = tags.get("building") not in (
            None, "no"
        )

        is_parking = (
            tags.get("amenity") == "parking"
        )

        if not is_building and not is_parking:
            continue

        source_id = (
            f"{element['type']}/{element['id']}"
        )

        try:
            geometry = osm_to_geometry(element)
            geometry = validate_geometry(geometry)
            geometry = project_geometry(geometry)

            if geometry is None:
                raise ValueError("Geometry unavailable")

            if geometry.geom_type not in (
                "Polygon", "MultiPolygon"
            ):
                raise ValueError(
                    "Non-polygon geometry"
                )

            if geometry.is_empty or not geometry.is_valid:
                raise ValueError("Invalid geometry")

            if geometry.area <= 0:
                raise ValueError("Non-positive area")

            feature = {
                "osm_id": source_id,
                "geometry": geometry,
                "tags": tags
            }

            if is_building:
                buildings.append(feature)

            if is_parking:
                parking_areas.append(feature)

        except Exception as error:

            issues.append({
                "source_id": source_id,
                "building": is_building,
                "parking": is_parking,
                "error": str(error)
            })

    return buildings, parking_areas, issues


class SpatialIndex:
    """Spatial index for efficient feature retrieval."""

    def __init__(self, features):

        self.features = features

        self.tree = STRtree([
            feature["geometry"]
            for feature in features
        ])

    def nearby(self, geometry, distance=250):

        """Return features within a specified distance."""

        if geometry is None or geometry.is_empty:
            return []

        if distance < 0:
            raise ValueError("Distance cannot be negative")

        indices = self.tree.query(
            geometry,
            predicate="dwithin",
            distance=distance
        )

        return [
            self.features[int(index)]
            for index in indices
        ]

    def intersecting(self, geometry):

        """Return features intersecting a geometry."""

        if geometry is None or geometry.is_empty:
            return []

        indices = self.tree.query(
            geometry,
            predicate="intersects"
        )

        return [
            self.features[int(index)]
            for index in indices
        ]


def main():

    start = time.perf_counter()

    OUTPUT_DIR.mkdir(exist_ok=True)

    print("=== NATIONWIDE SPATIAL INDEX ===")

    with open(
        DATA_DIR / "germany_nearby.json",
        encoding="utf-8"
    ) as file:
        data = json.load(file)

    if data.get("complete") is not True:
        raise ValueError(
            "Nationwide source dataset is incomplete"
        )

    elements = data["elements"]

    print(f"Source features: {len(elements)}")
    print("Validating and projecting geometries...")

    buildings, parking_areas, issues = (
        prepare_features(elements)
    )

    print("\n=== GEOMETRY PROCESSING ===")
    print(f"Valid buildings: {len(buildings)}")
    print(f"Valid parking polygons: {len(parking_areas)}")
    print(f"Rejected feature records: {len(issues)}")

    print("\n=== BUILDING SPATIAL INDEXES ===")

    building_index = SpatialIndex(buildings)
    parking_index = SpatialIndex(parking_areas)

    print("Building index created")
    print("Parking index created")

    # Verify using our known Berlin stores
    with open(
        DATA_DIR / "export.json",
        encoding="utf-8"
    ) as file:
        stores = json.load(file)["elements"]

    print("\n=== SPATIAL INDEX SMOKE TEST ===")

    for store in stores:

        geometry = project_geometry(
            validate_geometry(
                osm_to_geometry(store)
            )
        )

        name = store.get("tags", {}).get(
            "name", "Unknown"
        )

        nearby_buildings = building_index.nearby(
            geometry, 250
        )

        nearby_parking = parking_index.nearby(
            geometry, 250
        )

        intersecting_buildings = (
            building_index.intersecting(geometry)
        )

        print(f"\nStore: {name}")

        print(
            f"Buildings within 250 m: "
            f"{len(nearby_buildings)}"
        )

        print(
            f"Parking within 250 m: "
            f"{len(nearby_parking)}"
        )

        print(
            f"Intersecting buildings: "
            f"{len(intersecting_buildings)}"
        )

    report = {
        "source_features": len(elements),
        "valid_buildings": len(buildings),
        "valid_parking_polygons": len(parking_areas),
        "rejected_features": len(issues),
        "issue_types": dict(Counter(
            issue["error"] for issue in issues
        )),
        "issues": issues
    }

    report_path = (
        OUTPUT_DIR / "geometry_quality_report.json"
    )

    with open(
        report_path, "w", encoding="utf-8"
    ) as file:
        json.dump(report, file, indent=2)

    elapsed = time.perf_counter() - start

    print("\n=== PROCESSING SUMMARY ===")
    print(f"Execution time: {elapsed:.2f} seconds")
    print(f"Quality report: {report_path}")
    print("SPATIAL INDEX TEST COMPLETED")


if __name__ == "__main__":
    main()
