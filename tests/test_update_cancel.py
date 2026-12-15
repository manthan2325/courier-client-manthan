
from unittest.mock import Mock

import pytest

from courier_client.client import FastShipClient
from courier_client.errors import (
    CancellationNotAllowed,
    HTTPStatusError
)


def create_client():
    return FastShipClient(
        base_url="https://api.fastship.com",
        token="test_token"
    )


def test_update_address_success():

    client = create_client()

    mock_response = Mock()
    mock_response.status_code = 200

    client.put = Mock(return_value=mock_response)

    result = client.update_address(
        "FS123456789",
        "Bengaluru, Karnataka"
    )

    assert result is True

    client.put.assert_called_once_with(
        "/v1/shipments/FS123456789/address",
        json={"address": "Bengaluru, Karnataka"}
    )

    client.close()


def test_update_address_unexpected_status():

    client = create_client()

    mock_response = Mock()
    mock_response.status_code = 500

    client.put = Mock(return_value=mock_response)

    with pytest.raises(HTTPStatusError):
        client.update_address(
            "FS123456789",
            "Bengaluru, Karnataka"
        )

    client.close()


def test_cancel_success_204():

    client = create_client()

    mock_response = Mock()
    mock_response.status_code = 204

    # If .json() is called, the test should fail.
    mock_response.json.side_effect = AssertionError(
        "JSON must not be parsed for HTTP 204"
    )

    client.delete = Mock(return_value=mock_response)

    result = client.cancel("FS123456789")

    assert result is True

    mock_response.json.assert_not_called()

    client.delete.assert_called_once_with(
        "/v1/shipments/FS123456789"
    )

    client.close()


def test_cancel_already_picked_up_409():

    client = create_client()

    mock_response = Mock()
    mock_response.status_code = 409

    mock_response.json.return_value = {
        "code": "ALREADY_PICKED_UP",
        "message": "Shipment already picked up"
    }

    client.delete = Mock(return_value=mock_response)

    with pytest.raises(
        CancellationNotAllowed,
        match="Shipment already picked up"
    ):
        client.cancel("FS555555555")

    client.close()
