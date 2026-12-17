
from shapely.geometry import Point, box

from spatial_index import SpatialIndex


def create_features():

    return [
        {
            "osm_id": "way/1",
            "geometry": box(0, 0, 10, 10),
            "tags": {"building": "yes"}
        },
        {
            "osm_id": "way/2",
            "geometry": box(30, 30, 40, 40),
            "tags": {"building": "yes"}
        },
        {
            "osm_id": "way/3",
            "geometry": box(100, 100, 110, 110),
            "tags": {"building": "yes"}
        }
    ]


def test_intersecting_features():

    index = SpatialIndex(create_features())

    results = index.intersecting(Point(5, 5))

    assert len(results) == 1
    assert results[0]["osm_id"] == "way/1"


def test_distance_search():

    index = SpatialIndex(create_features())

    results = index.nearby(
        Point(5, 5),
        distance=40
    )

    identifiers = {
        feature["osm_id"]
        for feature in results
    }

    assert identifiers == {
        "way/1",
        "way/2"
    }


def test_no_intersecting_features():

    index = SpatialIndex(create_features())

    results = index.intersecting(
        Point(500, 500)
    )

    assert results == []


def test_empty_spatial_index():

    index = SpatialIndex([])

    assert index.intersecting(Point(0, 0)) == []

    assert index.nearby(
        Point(0, 0),
        distance=50
    ) == []


def test_missing_search_geometry():

    index = SpatialIndex(create_features())

    assert index.intersecting(None) == []
    assert index.nearby(None) == []
