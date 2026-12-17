
import pytest

from shapely.geometry import Point

from geometry_utils import (
    osm_to_geometry,
    validate_geometry,
    project_geometry
)


def make_ring(xmin, ymin, xmax, ymax):

    return [
        {"lon": xmin, "lat": ymin},
        {"lon": xmax, "lat": ymin},
        {"lon": xmax, "lat": ymax},
        {"lon": xmin, "lat": ymax},
        {"lon": xmin, "lat": ymin}
    ]


def test_multipolygon_with_hole():

    element = {
        "type": "relation",
        "id": 100,
        "tags": {
            "type": "multipolygon",
            "building": "retail"
        },
        "members": [
            {
                "type": "way",
                "ref": 101,
                "role": "outer",
                "geometry": make_ring(
                    13.40, 52.52, 13.44, 52.56
                )
            },
            {
                "type": "way",
                "ref": 102,
                "role": "inner",
                "geometry": make_ring(
                    13.41, 52.53, 13.43, 52.55
                )
            }
        ]
    }

    geometry = validate_geometry(
        osm_to_geometry(element)
    )

    assert geometry is not None
    assert geometry.is_valid

    # Point inside the outer polygon
    assert geometry.covers(Point(13.405, 52.525))

    # Point inside the hole must be excluded
    assert not geometry.covers(Point(13.42, 52.54))

    assert geometry.area == pytest.approx(0.0012)


def test_site_relation_multiple_buildings():

    element = {
        "type": "relation",
        "id": 200,
        "tags": {
            "type": "site",
            "shop": "doityourself"
        },
        "members": [
            {
                "type": "way",
                "ref": 201,
                "role": "",
                "geometry": make_ring(
                    13.400, 52.520, 13.401, 52.521
                )
            },
            {
                "type": "way",
                "ref": 202,
                "role": "",
                "geometry": make_ring(
                    13.403, 52.520, 13.404, 52.521
                )
            }
        ]
    }

    geometry = validate_geometry(
        osm_to_geometry(element)
    )

    assert geometry is not None
    assert geometry.is_valid
    assert geometry.geom_type == "MultiPolygon"
    assert len(geometry.geoms) == 2

    projected = project_geometry(geometry)

    assert projected is not None
    assert projected.is_valid
    assert projected.area > 0


@pytest.mark.parametrize(
    "longitude, latitude",
    [
        (181, 52.52),
        (-181, 52.52),
        (13.405, 91),
        (13.405, -91),
        (float("nan"), 52.52),
        (13.405, float("inf"))
    ]
)
def test_reject_invalid_coordinate_values(
    longitude, latitude
):

    element = {
        "type": "node",
        "id": 300,
        "lon": longitude,
        "lat": latitude
    }

    with pytest.raises(ValueError):

        osm_to_geometry(element)
