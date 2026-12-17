
from unittest.mock import Mock, patch

import pytest
import requests

import overpass_client


def make_response(payload):

    response = Mock()

    response.raise_for_status.return_value = None
    response.json.return_value = payload

    return response


def test_successful_api_response():

    payload = {
        "elements": [
            {"type": "node", "id": 1}
        ]
    }

    response = make_response(payload)

    with patch(
        "overpass_client.requests.post",
        return_value=response
    ) as mocked_post:

        result = overpass_client.run_overpass_query(
            "[out:json];node(1);out;"
        )

    assert result == payload
    assert mocked_post.call_count == 1


def test_retry_after_connection_error():

    payload = {"elements": []}

    response = make_response(payload)

    with patch(
        "overpass_client.requests.post",
        side_effect=[
            requests.ConnectionError(
                "Simulated connection failure"
            ),
            response
        ]
    ) as mocked_post:

        with patch("overpass_client.time.sleep"):

            result = overpass_client.run_overpass_query(
                "[out:json];node(1);out;"
            )

    assert result == payload
    assert mocked_post.call_count == 2


def test_api_failure_after_retries():

    with patch(
        "overpass_client.requests.post",
        side_effect=requests.Timeout(
            "Simulated timeout"
        )
    ) as mocked_post:

        with patch("overpass_client.time.sleep"):

            with pytest.raises(requests.Timeout):

                overpass_client.run_overpass_query(
                    "[out:json];node(1);out;"
                )

    assert (
        mocked_post.call_count
        == overpass_client.MAX_RETRIES
    )


def test_reject_incomplete_api_response():

    response = make_response({
        "elements": [],
        "remark": "Query timed out"
    })

    with patch(
        "overpass_client.requests.post",
        return_value=response
    ):

        with patch("overpass_client.time.sleep"):

            with pytest.raises(ValueError):

                overpass_client.run_overpass_query(
                    "[out:json];node(1);out;"
                )
