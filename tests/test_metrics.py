
import pytest

from shapely.geometry import Point, box

from spatial_index import SpatialIndex

from enrich_stores import (
    combine_geometries,
    area_m2,
    normalize_brand,
    match_roofs,
    match_parking
)


def test_union_prevents_double_counting():

    features = [
        {"geometry": box(0, 0, 10, 10)},
        {"geometry": box(5, 0, 15, 10)}
    ]

    combined = combine_geometries(features)

    # Individual areas total 200 m²,
    # but 50 m² overlap.
    assert combined.area == pytest.approx(150)


def test_missing_area_returns_none():

    assert area_m2(None) is None
    assert combine_geometries([]) is None


@pytest.mark.parametrize(
    "value, expected",
    [
        ("HORNBACH", "hornbach"),
        ("Hornbach Baumarkt", "hornbach"),
        ("toom Baumarkt", "toom"),
        (" TOOM ", "toom"),
        ("Other Retailer", None),
        (None, None)
    ]
)
def test_brand_normalization(value, expected):

    assert normalize_brand(value) == expected


def test_roof_matching():

    buildings = [
        {
            "osm_id": "way/1",
            "geometry": box(0, 0, 20, 20),
            "tags": {"building": "retail"}
        }
    ]

    index = SpatialIndex(buildings)

    geometry, matched, status = match_roofs(
        Point(5, 5),
        index
    )

    assert len(matched) == 1
    assert area_m2(geometry) == 400
    assert status == "spatial_candidate"


def test_shared_roof_classification():

    buildings = [
        {
            "osm_id": "way/1",
            "geometry": box(0, 0, 20, 20),
            "tags": {
                "building": "retail",
                "shop": "mall"
            }
        }
    ]

    geometry, matched, status = match_roofs(
        Point(5, 5),
        SpatialIndex(buildings)
    )

    assert status == "shared_building_footprint"
    assert area_m2(geometry) == 400


def test_operator_matched_parking():

    parking = [
        {
            "osm_id": "way/10",
            "geometry": box(20, 0, 40, 20),
            "tags": {
                "amenity": "parking",
                "parking": "surface",
                "operator": "HORNBACH"
            }
        }
    ]

    geometry, matched, unverified, status = match_parking(
        Point(0, 0),
        "hornbach",
        SpatialIndex(parking)
    )

    assert len(matched) == 1
    assert area_m2(geometry) == 400
    assert status == "operator_or_brand_match"


def test_conflicting_parking_operator_excluded():

    parking = [
        {
            "osm_id": "way/11",
            "geometry": box(20, 0, 40, 20),
            "tags": {
                "amenity": "parking",
                "parking": "surface",
                "operator": "Other Retailer"
            }
        }
    ]

    geometry, matched, unverified, status = match_parking(
        Point(0, 0),
        "hornbach",
        SpatialIndex(parking)
    )

    assert geometry is None
    assert matched == []


def test_unverified_parking_preserved():

    parking = [
        {
            "osm_id": "way/12",
            "geometry": box(20, 0, 40, 20),
            "tags": {
                "amenity": "parking",
                "parking": "surface",
                "access": "customers"
            }
        }
    ]

    geometry, matched, unverified, status = match_parking(
        Point(0, 0),
        "toom",
        SpatialIndex(parking)
    )

    assert geometry is None
    assert matched == []
    assert len(unverified) == 1
    assert status == "unverified"


def test_private_parking_excluded():

    parking = [
        {
            "osm_id": "way/13",
            "geometry": box(20, 0, 40, 20),
            "tags": {
                "amenity": "parking",
                "parking": "surface",
                "operator": "toom",
                "access": "private"
            }
        }
    ]

    geometry, matched, unverified, status = match_parking(
        Point(0, 0),
        "toom",
        SpatialIndex(parking)
    )

    assert geometry is None
    assert matched == []


def test_building_mall_classification():

    buildings = [
        {
            "osm_id": "way/100",
            "geometry": box(0, 0, 100, 100),
            "tags": {"building": "mall"}
        }
    ]

    geometry, matched, status = match_roofs(
        Point(50, 50),
        SpatialIndex(buildings)
    )

    assert status == "shared_building_footprint"
    assert geometry.area == pytest.approx(10000)


def test_weak_roof_overlap_flagged():

    buildings = [
        {
            "osm_id": "way/101",
            "geometry": box(9.99, 0, 30, 10),
            "tags": {"building": "retail"}
        }
    ]

    store = box(0, 0, 10, 10)

    geometry, matched, status = match_roofs(
        store,
        SpatialIndex(buildings)
    )

    assert len(matched) == 1
    assert status == "weak_overlap_requires_review"

    assert store.intersection(
        buildings[0]["geometry"]
    ).area == pytest.approx(0.1)
