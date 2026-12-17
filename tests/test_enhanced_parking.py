
import json

import pytest

from shapely.geometry import Point, box
from shapely import from_wkt

import improve_parking


def make_store(
    source_id="osm/node/1",
    x=0,
    y=0,
    brand="hornbach"
):

    return {
        "source_id": source_id,
        "brand": brand,
        "store_geometry_wkt": Point(x, y).wkt,
        "parking_area_m2": None,
        "parking_source_ids": []
    }


def make_parking(
    osm_id="way/100",
    geometry=None,
    **extra_tags
):

    if geometry is None:
        geometry = box(10, 0, 30, 20)

    tags = {
        "amenity": "parking",
        "parking": "surface",
        "access": "customers"
    }

    tags.update(extra_tags)

    return {
        "osm_id": osm_id,
        "geometry": geometry,
        "tags": tags
    }


def run_demo(
    monkeypatch,
    tmp_path,
    records,
    parking_features
):

    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"

    data_dir.mkdir()
    output_dir.mkdir()

    input_file = (
        output_dir / "commercial_poi_germany.json"
    )

    input_file.write_text(
        json.dumps(records),
        encoding="utf-8"
    )

    nearby_file = (
        data_dir / "germany_nearby.json"
    )

    nearby_file.write_text(
        json.dumps({
            "complete": True,
            "elements": []
        }),
        encoding="utf-8"
    )

    monkeypatch.setattr(
        improve_parking,
        "DATA_DIR",
        data_dir
    )

    monkeypatch.setattr(
        improve_parking,
        "OUTPUT_DIR",
        output_dir
    )

    monkeypatch.setattr(
        improve_parking,
        "prepare_features",
        lambda elements: (
            [],
            parking_features,
            []
        )
    )

    improve_parking.main()

    result_file = (
        output_dir / "commercial_poi_enhanced.json"
    )

    return json.loads(
        result_file.read_text(encoding="utf-8")
    )


def test_accept_customer_parking(
    monkeypatch,
    tmp_path
):

    results = run_demo(
        monkeypatch,
        tmp_path,
        [make_store()],
        [make_parking()]
    )

    record = results[0]

    assert (
        record["parking_confidence"]
        == "medium_spatial_candidate"
    )

    assert (
        record["estimated_parking_area_m2"]
        == pytest.approx(400)
    )

    assert record["parking_area_m2"] is None

    geometry = from_wkt(
        record["estimated_parking_geometry_wkt"]
    )

    assert geometry.is_valid
    assert geometry.area == pytest.approx(400)


@pytest.mark.parametrize(
    "tags",
    [
        {"access": "private"},
        {"access": "no"},
        {"access": "yes"},
        {"parking": "underground"},
        {"operator": "Other Retailer"},
        {"brand": "toom"}
    ]
)
def test_reject_unsuitable_parking(
    monkeypatch,
    tmp_path,
    tags
):

    results = run_demo(
        monkeypatch,
        tmp_path,
        [make_store()],
        [make_parking(**tags)]
    )

    record = results[0]

    assert (
        record["estimated_parking_area_m2"]
        is None
    )

    assert (
        record["parking_confidence"]
        == "unavailable"
    )


def test_reject_small_parking(
    monkeypatch,
    tmp_path
):

    parking = make_parking(
        geometry=box(10, 0, 20, 10)
    )

    results = run_demo(
        monkeypatch,
        tmp_path,
        [make_store()],
        [parking]
    )

    assert (
        results[0]["estimated_parking_area_m2"]
        is None
    )


def test_reject_distant_parking(
    monkeypatch,
    tmp_path
):

    parking = make_parking(
        geometry=box(100, 0, 120, 20)
    )

    results = run_demo(
        monkeypatch,
        tmp_path,
        [make_store()],
        [parking]
    )

    assert (
        results[0]["estimated_parking_area_m2"]
        is None
    )


def test_preserve_original_parking(
    monkeypatch,
    tmp_path
):

    store = make_store()

    store["parking_area_m2"] = 800
    store["parking_source_ids"] = ["way/200"]

    results = run_demo(
        monkeypatch,
        tmp_path,
        [store],
        [make_parking()]
    )

    record = results[0]

    assert record["parking_area_m2"] == 800

    assert (
        record["parking_confidence"]
        == "high_operator_match"
    )

    assert (
        record["estimated_parking_area_m2"]
        is None
    )


def test_assign_to_closest_target_store(
    monkeypatch,
    tmp_path
):

    stores = [
        make_store(
            source_id="osm/node/1",
            x=0
        ),
        make_store(
            source_id="osm/node/2",
            x=40
        )
    ]

    parking = make_parking(
        geometry=box(15, 0, 35, 20)
    )

    results = run_demo(
        monkeypatch,
        tmp_path,
        stores,
        [parking]
    )

    assert (
        results[0]["estimated_parking_area_m2"]
        is None
    )

    assert (
        results[1]["estimated_parking_area_m2"]
        == pytest.approx(400)
    )


def test_reject_ambiguous_assignment(
    monkeypatch,
    tmp_path
):

    stores = [
        make_store(
            source_id="osm/node/1",
            x=0
        ),
        make_store(
            source_id="osm/node/2",
            x=40
        )
    ]

    parking = make_parking(
        geometry=box(10, 0, 30, 20)
    )

    results = run_demo(
        monkeypatch,
        tmp_path,
        stores,
        [parking]
    )

    assert all(
        r["estimated_parking_area_m2"] is None
        for r in results
    )


def test_estimated_union_avoids_overlap(
    monkeypatch,
    tmp_path
):

    parking_features = [
        make_parking(
            osm_id="way/100",
            geometry=box(10, 0, 30, 20)
        ),
        make_parking(
            osm_id="way/101",
            geometry=box(20, 0, 40, 20)
        )
    ]

    results = run_demo(
        monkeypatch,
        tmp_path,
        [make_store()],
        parking_features
    )

    assert (
        results[0]["estimated_parking_area_m2"]
        == pytest.approx(600)
    )
