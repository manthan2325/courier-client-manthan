
import pytest
from unittest.mock import Mock

from datetime import date
from decimal import Decimal

from courier_client.client import FastShipClient
from courier_client.models import ShipmentRequest, Shipment
from courier_client.errors import HTTPResponseError


@pytest.fixture
def client():
    return FastShipClient(
        base_url="https://api.fastship.test",
        token="test-token"
    )


@pytest.fixture
def shipment_request():
    return ShipmentRequest(
        order_id="ORDER123",
        consignee="Manthan",
        phone="9876543210",
        pincode="411001",
        weight_g=500,
        cod_amount=Decimal("750.00")
    )


def make_response(status_code, data=None):
    response = Mock()
    response.status_code = status_code
    response.json.return_value = data
    return response


# 1. Successful shipment creation

def test_create_shipment_success(client, shipment_request):
    response = make_response(
        201,
        {
            "awb": "FS123456789",
            "status": "CREATED",
            "eta": "2026-12-20"
        }
    )

    client.session.request = Mock(return_value=response)

    result = client.create_shipment(
        shipment_request,
        idempotency_key="unique-key-123"
    )

    assert isinstance(result, Shipment)
    assert result.awb == "FS123456789"
    assert result.status == "CREATED"
    assert result.eta == date(2026, 12, 20)


# 2. Verify request payload and headers

def test_create_shipment_sends_correct_payload(
    client,
    shipment_request
):
    response = make_response(
        201,
        {
            "awb": "FS123456789",
            "status": "CREATED",
            "eta": "2026-12-20"
        }
    )

    client.session.request = Mock(return_value=response)

    client.create_shipment(
        shipment_request,
        idempotency_key="unique-key-123"
    )

    call_kwargs = client.session.request.call_args.kwargs

    assert call_kwargs["method"] == "POST"
    assert call_kwargs["url"] == (
        "https://api.fastship.test/v1/shipments"
    )

    assert call_kwargs["json"] == {
        "order_id": "ORDER123",
        "consignee": "Manthan",
        "phone": "9876543210",
        "pincode": "411001",
        "weight_g": 500,
        "cod_amount": "750.00"
    }

    assert call_kwargs["headers"]["Idempotency-Key"] == (
        "unique-key-123"
    )


# 3. Invalid request object

def test_create_shipment_invalid_request(client):
    with pytest.raises(TypeError):
        client.create_shipment(
            request="invalid",
            idempotency_key="unique-key-123"
        )


# 4. Empty idempotency key

def test_create_shipment_empty_idempotency_key(
    client,
    shipment_request
):
    with pytest.raises(ValueError):
        client.create_shipment(
            shipment_request,
            idempotency_key=""
        )


# 5. Invalid JSON response

def test_create_shipment_invalid_json(
    client,
    shipment_request
):
    response = Mock()
    response.status_code = 201
    response.json.side_effect = ValueError("Invalid JSON")

    client.session.request = Mock(return_value=response)

    with pytest.raises(HTTPResponseError):
        client.create_shipment(
            shipment_request,
            idempotency_key="unique-key-123"
        )


# 6. Response must be a dictionary

def test_create_shipment_invalid_response_type(
    client,
    shipment_request
):
    response = make_response(201, ["invalid", "response"])

    client.session.request = Mock(return_value=response)

    with pytest.raises(HTTPResponseError):
        client.create_shipment(
            shipment_request,
            idempotency_key="unique-key-123"
        )


# 7. Missing required response fields

def test_create_shipment_missing_fields(
    client,
    shipment_request
):
    response = make_response(
        201,
        {
            "awb": "FS123456789",
            "status": "CREATED"
        }
    )

    client.session.request = Mock(return_value=response)

    with pytest.raises(HTTPResponseError):
        client.create_shipment(
            shipment_request,
            idempotency_key="unique-key-123"
        )


# 8. Invalid ETA format

def test_create_shipment_invalid_eta(
    client,
    shipment_request
):
    response = make_response(
        201,
        {
            "awb": "FS123456789",
            "status": "CREATED",
            "eta": "20-12-2026"
        }
    )

    client.session.request = Mock(return_value=response)

    with pytest.raises(HTTPResponseError):
        client.create_shipment(
            shipment_request,
            idempotency_key="unique-key-123"
        )
