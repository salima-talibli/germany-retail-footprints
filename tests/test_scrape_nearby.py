
import json
import hashlib

import pytest

import scrape_nearby


STORES = [
    {"type": "node", "id": 1},
    {"type": "way", "id": 2}
]

TIMESTAMP = "2026-11-25T20:10:37Z"


def write_cache(tmp_path, monkeypatch, data):

    monkeypatch.setattr(
        scrape_nearby,
        "CACHE_DIR",
        tmp_path
    )

    query = scrape_nearby.build_query(
        STORES,
        TIMESTAMP
    )

    cache_key = hashlib.sha256(
        query.encode("utf-8")
    ).hexdigest()[:16]

    path = tmp_path / f"batch_001_{cache_key}.json"

    path.write_text(
        json.dumps(data),
        encoding="utf-8"
    )

    return path


def test_complete_response_accepted():

    scrape_nearby.validate_batch_response(
        {"elements": STORES},
        STORES
    )


def test_incomplete_response_rejected():

    with pytest.raises(
        ValueError,
        match="Missing requested stores"
    ):

        scrape_nearby.validate_batch_response(
            {"elements": [STORES[0]]},
            STORES
        )


def test_valid_cache_reused(
    tmp_path,
    monkeypatch
):

    payload = {"elements": STORES}

    write_cache(
        tmp_path,
        monkeypatch,
        payload
    )

    def unexpected_request(query):

        pytest.fail(
            "Valid cache should not trigger API request"
        )

    monkeypatch.setattr(
        scrape_nearby,
        "run_overpass_query",
        unexpected_request
    )

    result, cached = scrape_nearby.fetch_batch(
        STORES,
        TIMESTAMP,
        1
    )

    assert result == payload
    assert cached is True


def test_incomplete_cache_refetched(
    tmp_path,
    monkeypatch
):

    incomplete = {"elements": [STORES[0]]}
    complete = {"elements": STORES}

    cache_path = write_cache(
        tmp_path,
        monkeypatch,
        incomplete
    )

    monkeypatch.setattr(
        scrape_nearby,
        "run_overpass_query",
        lambda query: complete
    )

    result, cached = scrape_nearby.fetch_batch(
        STORES,
        TIMESTAMP,
        1
    )

    assert result == complete
    assert cached is False

    saved = json.loads(
        cache_path.read_text(encoding="utf-8")
    )

    assert saved == complete


def test_incomplete_fresh_response_rejected(
    tmp_path,
    monkeypatch
):

    monkeypatch.setattr(
        scrape_nearby,
        "CACHE_DIR",
        tmp_path
    )

    monkeypatch.setattr(
        scrape_nearby,
        "run_overpass_query",
        lambda query: {"elements": [STORES[0]]}
    )

    with pytest.raises(
        ValueError,
        match="Missing requested stores"
    ):

        scrape_nearby.fetch_batch(
            STORES,
            TIMESTAMP,
            1
        )

    assert list(tmp_path.glob("*.json")) == []


@pytest.mark.parametrize(
    "payload",
    [
        [],
        {"elements": None},
        {"elements": STORES, "remark": "Timeout"},
        {"elements": [{"type": "node"}]}
    ]
)
def test_malformed_response_rejected(payload):

    with pytest.raises(ValueError):

        scrape_nearby.validate_batch_response(
            payload,
            STORES
        )
