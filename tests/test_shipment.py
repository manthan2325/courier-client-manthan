
from decimal import Decimal
from datetime import date
from unittest.mock import Mock

from courier_client.client import FastShipClient
from courier_client.models import ShipmentRequest, Shipment


def test_create_shipment():

    client = FastShipClient(
        base_url="https://api.fastship.com",
        token="test_token"
    )

    # Create shipment request
    shipment_request = ShipmentRequest(
        order_id="ORD-1001",
        consignee="Asha",
        phone="9876543210",
        pincode="600001",
        weight_g=750,
        cod_amount=Decimal("499.00")
    )

    # Mock server response
    mock_response = Mock()

    mock_response.status_code = 201

    mock_response.json.return_value = {
        "awb": "FS123456789",
        "status": "CREATED",
        "eta": "2026-11-26"
    }

    # Replace actual HTTP request with mock
    client.post = Mock(return_value=mock_response)

    # Call create_shipment
    shipment = client.create_shipment(
        shipment_request,
        idempotency_key="ORD-1001-v1"
    )

    # Verify returned object
    assert isinstance(shipment, Shipment)

    assert shipment.awb == "FS123456789"
    assert shipment.status == "CREATED"
    assert shipment.eta == date(2026, 11, 26)

    # Verify request details
    client.post.assert_called_once()

    call_kwargs = client.post.call_args.kwargs

    assert call_kwargs["json"]["cod_amount"] == "499.00"
    assert call_kwargs["headers"]["Idempotency-Key"] == "ORD-1001-v1"

    client.close()

    print("M3 shipment creation test passed!")


if __name__ == "__main__":
    test_create_shipment()
