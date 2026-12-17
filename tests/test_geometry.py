
import pytest

from shapely.geometry import Point, Polygon

from geometry_utils import (
    osm_to_geometry,
    validate_geometry,
    project_geometry
)


def test_osm_node_conversion():

    element = {
        "type": "node",
        "id": 1,
        "lat": 52.52,
        "lon": 13.405
    }

    geometry = osm_to_geometry(element)

    assert geometry is not None
    assert geometry.geom_type == "Point"
    assert geometry.x == pytest.approx(13.405)
    assert geometry.y == pytest.approx(52.52)


def test_osm_polygon_conversion():

    element = {
        "type": "way",
        "id": 2,
        "geometry": [
            {"lon": 13.400, "lat": 52.520},
            {"lon": 13.401, "lat": 52.520},
            {"lon": 13.401, "lat": 52.521},
            {"lon": 13.400, "lat": 52.521},
            {"lon": 13.400, "lat": 52.520}
        ]
    }

    geometry = osm_to_geometry(element)

    assert geometry is not None
    assert geometry.geom_type == "Polygon"
    assert geometry.is_valid
    assert geometry.area > 0


def test_missing_geometry():

    element = {
        "type": "way",
        "id": 3
    }

    assert osm_to_geometry(element) is None



def test_invalid_coordinates():

    element = {
        "type": "node",
        "id": 4,
        "lat": 999,
        "lon": 13.405
    }

    with pytest.raises(
        ValueError,
        match="Coordinates outside WGS84 bounds"
    ):
        osm_to_geometry(element)



def test_empty_geometry():

    assert validate_geometry(Polygon()) is None


def test_invalid_polygon_repair():

    polygon = Polygon([
        (0, 0),
        (2, 2),
        (0, 2),
        (2, 0),
        (0, 0)
    ])

    assert not polygon.is_valid

    repaired = validate_geometry(polygon)

    assert repaired is not None
    assert repaired.is_valid
    assert not repaired.is_empty


def test_coordinate_transformation():

    geographic_point = Point(13.405, 52.52)

    projected = project_geometry(geographic_point)

    assert projected is not None
    assert projected.is_valid

    # Approximate expected UTM coordinates for Berlin
    assert 790000 < projected.x < 810000
    assert 5820000 < projected.y < 5840000


def test_projected_polygon_area():

    polygon = Polygon([
        (13.400, 52.520),
        (13.401, 52.520),
        (13.401, 52.521),
        (13.400, 52.521),
        (13.400, 52.520)
    ])

    projected = project_geometry(polygon)

    assert projected is not None
    assert projected.is_valid

    # Expected area in square metres
    assert 7000 < projected.area < 10000

