
import math

from shapely.geometry import Point, Polygon, LineString
from shapely import make_valid
from shapely import transform, polygonize_full, unary_union
from pyproj import Transformer

SOURCE_CRS = "EPSG:4326"
TARGET_CRS = "EPSG:25832"

transformer = Transformer.from_crs(
    SOURCE_CRS,
    TARGET_CRS,
    always_xy=True
)


def get_coordinates(points):
    """Extract and validate longitude/latitude coordinates."""

    coordinates = []

    for point in points:

        lon = float(point["lon"])
        lat = float(point["lat"])

        if not math.isfinite(lon) or not math.isfinite(lat):
            raise ValueError("Non-finite coordinates")

        if not (-180 <= lon <= 180 and -90 <= lat <= 90):
            raise ValueError("Coordinates outside WGS84 bounds")

        coordinates.append((lon, lat))

    return coordinates


def relation_to_geometry(element):
    """Convert an OSM multipolygon relation into an area."""

    if element.get("tags", {}).get("type") != "multipolygon":
        return None

    outer_lines = []
    inner_lines = []

    for member in element.get("members", []):

        if member.get("type") != "way":
            raise ValueError("Unsupported multipolygon member")

        coordinates = get_coordinates(
            member.get("geometry") or []
        )

        if len(coordinates) < 2:
            raise ValueError("Incomplete relation geometry")

        line = LineString(coordinates)
        role = member.get("role")

        if role == "outer":
            outer_lines.append(line)

        elif role == "inner":
            inner_lines.append(line)

        else:
            raise ValueError("Unsupported relation member role")

    if not outer_lines:
        return None

    # Assemble outer boundaries
    outer_polygons, cuts, dangles, invalid = polygonize_full(
        outer_lines
    )

    if any(not g.is_empty for g in (cuts, dangles, invalid)):
        raise ValueError("Incomplete outer boundaries")

    if outer_polygons.is_empty:
        return None

    geometry = unary_union(list(outer_polygons.geoms))

    # Assemble and subtract internal holes
    if inner_lines:

        inner_polygons, cuts, dangles, invalid = polygonize_full(
            inner_lines
        )

        if any(not g.is_empty for g in (cuts, dangles, invalid)):
            raise ValueError("Incomplete inner boundaries")

        holes = unary_union(list(inner_polygons.geoms))

        if not geometry.covers(holes):
            raise ValueError("Inner boundary outside outer area")

        geometry = geometry.difference(holes)

    return geometry


def osm_to_geometry(element):
    """Convert an OSM element into a Shapely geometry."""

    element_type = element.get("type")

    if element_type == "node":

        coordinates = get_coordinates([element])

        return Point(coordinates[0])

    if element_type == "way":

        coordinates = get_coordinates(
            element.get("geometry") or []
        )

        if len(coordinates) < 4:
            return None

        if coordinates[0] != coordinates[-1]:
            return None

        return Polygon(coordinates)

    
    if element_type == "relation":

        relation_type = element.get("tags", {}).get("type")

        if relation_type == "site":
            return site_to_geometry(element)

        return relation_to_geometry(element)


    return None


def site_to_geometry(element):
    """Combine closed polygon members of an OSM site."""

    polygons = []

    for member in element.get("members", []):

        if member.get("type") != "way":
            continue

        coordinates = get_coordinates(
            member.get("geometry") or []
        )

        if len(coordinates) < 4:
            continue

        if coordinates[0] != coordinates[-1]:
            continue

        polygon = validate_geometry(
            Polygon(coordinates)
        )

        if polygon is not None and polygon.geom_type in (
            "Polygon", "MultiPolygon"
        ):
            polygons.append(polygon)

    if not polygons:
        return None

    return validate_geometry(unary_union(polygons))



def validate_geometry(geometry):
    """Repair invalid geometries and reject empty ones."""

    if geometry is None or geometry.is_empty:
        return None

    if not geometry.is_valid:
        geometry = make_valid(geometry)

    if geometry.is_empty or not geometry.is_valid:
        return None

    if geometry.geom_type not in (
        "Point", "Polygon", "MultiPolygon"
    ):
        return None

    return geometry


def project_geometry(geometry):
    """Transform geometry into EPSG:25832."""

    if geometry is None:
        return None

    projected = transform(
    geometry,
    transformer.transform,
    interleaved=False
)

    if not all(math.isfinite(v) for v in projected.bounds):
        raise ValueError("Invalid projected coordinates")

    return validate_geometry(projected)
