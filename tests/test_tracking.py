
import pytest
from unittest.mock import Mock
from datetime import datetime, timezone

from courier_client.client import FastShipClient
from courier_client.models import Tracking, TrackingEvent
from courier_client.errors import (
    HTTPResponseError,
    ShipmentNotFound
)


@pytest.fixture
def client():
    return FastShipClient(
        base_url="https://api.fastship.test",
        token="test-token"
    )


def make_response(status_code, data=None):
    response = Mock()
    response.status_code = status_code
    response.json.return_value = data
    return response


# 1. Successful tracking response

def test_track_success(client):
    response = make_response(
        200,
        {
            "awb": "FS123456789",
            "status": "IN_TRANSIT",
            "events": [
                {
                    "ts": "2026-11-22T09:30:00Z",
                    "location": "Chennai Hub",
                    "note": "Shipment arrived"
                },
                {
                    "ts": "2026-11-23T10:30:00Z",
                    "location": "Bangalore Hub",
                    "note": "Shipment dispatched"
                }
            ]
        }
    )

    client.session.request = Mock(return_value=response)

    result = client.track("FS123456789")

    assert isinstance(result, Tracking)
    assert result.awb == "FS123456789"
    assert result.status == "IN_TRANSIT"
    assert len(result.events) == 2

    assert isinstance(result.events[0], TrackingEvent)

    assert result.last_event == (
        "Shipment dispatched at Bangalore Hub"
    )


# 2. Verify tracking request URL

def test_track_correct_request_url(client):
    response = make_response(
        200,
        {
            "awb": "FS123456789",
            "status": "IN_TRANSIT",
            "events": []
        }
    )

    client.session.request = Mock(return_value=response)

    client.track("FS123456789")

    call_kwargs = client.session.request.call_args.kwargs

    assert call_kwargs["method"] == "GET"
    assert call_kwargs["url"] == (
        "https://api.fastship.test/"
        "v1/shipments/FS123456789/tracking"
    )


# 3. AWB validation

def test_track_empty_awb(client):
    with pytest.raises(ValueError):
        client.track("")


def test_track_invalid_awb_type(client):
    with pytest.raises(ValueError):
        client.track(12345)


# 4. Shipment not found

def test_track_shipment_not_found(client):
    response = make_response(
        404,
        {"message": "Shipment not found"}
    )

    client.session.request = Mock(return_value=response)

    with pytest.raises(ShipmentNotFound) as exc_info:
        client.track("FS999999999")

    assert exc_info.value.awb == "FS999999999"


# 5. Empty tracking events

def test_track_empty_events(client):
    response = make_response(
        200,
        {
            "awb": "FS123456789",
            "status": "CREATED",
            "events": []
        }
    )

    client.session.request = Mock(return_value=response)

    result = client.track("FS123456789")

    assert result.events == []
    assert result.last_event == "No tracking events available"


# 6. Invalid JSON response

def test_track_invalid_json(client):
    response = Mock()
    response.status_code = 200
    response.json.side_effect = ValueError("Invalid JSON")

    client.session.request = Mock(return_value=response)

    with pytest.raises(HTTPResponseError):
        client.track("FS123456789")


# 7. Response must be a dictionary

def test_track_invalid_response_type(client):
    response = make_response(200, ["invalid"])

    client.session.request = Mock(return_value=response)

    with pytest.raises(HTTPResponseError):
        client.track("FS123456789")


# 8. Missing required tracking fields

def test_track_missing_fields(client):
    response = make_response(
        200,
        {
            "awb": "FS123456789",
            "status": "IN_TRANSIT"
        }
    )

    client.session.request = Mock(return_value=response)

    with pytest.raises(HTTPResponseError):
        client.track("FS123456789")


# 9. Invalid tracking event structure

def test_track_invalid_event(client):
    response = make_response(
        200,
        {
            "awb": "FS123456789",
            "status": "IN_TRANSIT",
            "events": ["invalid event"]
        }
    )

    client.session.request = Mock(return_value=response)

    with pytest.raises(HTTPResponseError):
        client.track("FS123456789")


# 10. Invalid timestamp

def test_track_invalid_timestamp(client):
    response = make_response(
        200,
        {
            "awb": "FS123456789",
            "status": "IN_TRANSIT",
            "events": [
                {
                    "ts": "invalid-date",
                    "location": "Chennai Hub",
                    "note": "Shipment arrived"
                }
            ]
        }
    )

    client.session.request = Mock(return_value=response)

    with pytest.raises(HTTPResponseError):
        client.track("FS123456789")


# 11. Verify timestamps are timezone-aware

def test_track_timestamp_timezone(client):
    response = make_response(
        200,
        {
            "awb": "FS123456789",
            "status": "IN_TRANSIT",
            "events": [
                {
                    "ts": "2026-11-22T09:30:00Z",
                    "location": "Chennai Hub",
                    "note": "Shipment arrived"
                }
            ]
        }
    )

    client.session.request = Mock(return_value=response)

    result = client.track("FS123456789")

    timestamp = result.events[0].ts

    assert timestamp == datetime(
        2026, 11, 22, 9, 30, tzinfo=timezone.utc
    )
    assert timestamp.tzinfo is not None
