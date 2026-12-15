import logging
from datetime import date
from decimal import Decimal

import pytest
import requests
import responses

from courier_client.client import FastShipClient
from courier_client.errors import (
    AuthenticationError,
    BadRequest,
    CancellationNotAllowed,
    ConflictError,
    HTTPStatusError,
    RateLimited,
    ServerError,
    ShipmentNotFound,
    UpstreamTimeout,
    UpstreamUnavailable,
    ValidationFailed,
)
from courier_client.models import ShipmentRequest
from courier_client.retry import RetryPolicy

BASE_URL = "https://api.fastship.test"
SECRET_TOKEN = "secret-bearer-token-xyz-987"


def make_client(sleeps=None, max_attempts=3):
    recorded = sleeps if sleeps is not None else []
    policy = RetryPolicy(
        max_attempts=max_attempts,
        base_delay=0.1,
        max_jitter=0.0,
        sleep=lambda d: recorded.append(d),
        random_func=lambda a, b: 0.0,
    )
    return FastShipClient(
        base_url=BASE_URL,
        token=SECRET_TOKEN,
        retry_policy=policy,
    )


# ---------------------------------------------------------------------------
# 1. Endpoint successes
# ---------------------------------------------------------------------------


@responses.activate
def test_create_shipment_success():
    responses.add(
        responses.POST,
        f"{BASE_URL}/v1/shipments",
        json={"awb": "FS100001", "status": "CREATED", "eta": "2026-12-20"},
        status=201,
    )
    client = make_client()
    req = ShipmentRequest(
        order_id="ORD-1",
        consignee="Asha",
        phone="9876543210",
        pincode="560001",
        weight_g=500,
        cod_amount=Decimal("0.00"),
    )

    shipment = client.create_shipment(req, idempotency_key="idem-1")

    assert shipment.awb == "FS100001"
    assert shipment.status == "CREATED"
    assert shipment.eta == date(2026, 12, 20)
    assert responses.calls[0].request.headers["Idempotency-Key"] == "idem-1"


@responses.activate
def test_track_shipment_success():
    responses.add(
        responses.GET,
        f"{BASE_URL}/v1/shipments/FS123456789/tracking",
        json={
            "awb": "FS123456789",
            "status": "IN_TRANSIT",
            "events": [
                {
                    "ts": "2026-11-22T18:10:00Z",
                    "location": "Bengaluru Hub",
                    "note": "Arrived",
                }
            ],
        },
        status=200,
    )
    client = make_client()

    tracking = client.track("FS123456789")

    assert tracking.awb == "FS123456789"
    assert tracking.status == "IN_TRANSIT"
    assert len(tracking.events) == 1
    assert tracking.last_event == "Arrived at Bengaluru Hub"


@responses.activate
def test_update_address_success():
    responses.add(
        responses.PUT,
        f"{BASE_URL}/v1/shipments/FS123456789/address",
        json={"updated": True},
        status=200,
    )
    client = make_client()

    assert client.update_address("FS123456789", "Indiranagar, Bengaluru") is True


@responses.activate
def test_cancel_shipment_success():
    responses.add(
        responses.DELETE,
        f"{BASE_URL}/v1/shipments/FS123456789",
        status=204,
    )
    client = make_client()

    assert client.cancel("FS123456789") is True


@responses.activate
def test_list_shipments_success():
    responses.add(
        responses.GET,
        f"{BASE_URL}/v1/shipments",
        json={
            "items": [
                {"awb": "FS1", "status": "IN_TRANSIT", "eta": "2026-12-20"}
            ],
            "next_page": None,
        },
        status=200,
    )
    client = make_client()

    shipments = list(client.iter_shipments(status="IN_TRANSIT", page_size=10))

    assert len(shipments) == 1
    assert shipments[0].awb == "FS1"


# ---------------------------------------------------------------------------
# 2. M6 Error Mapping Table
# ---------------------------------------------------------------------------


@responses.activate
def test_error_400_bad_request():
    responses.add(
        responses.GET,
        f"{BASE_URL}/v1/shipments/FS1/tracking",
        json={"message": "Malformed query"},
        status=400,
    )
    client = make_client()
    with pytest.raises(BadRequest, match="Malformed query"):
        client.track("FS1")


@responses.activate
def test_error_401_authentication_error():
    responses.add(
        responses.GET,
        f"{BASE_URL}/v1/shipments/FS1/tracking",
        json={"message": "Invalid token"},
        status=401,
    )
    client = make_client()
    with pytest.raises(AuthenticationError, match="Invalid token"):
        client.track("FS1")


@responses.activate
def test_error_403_authentication_error():
    responses.add(
        responses.GET,
        f"{BASE_URL}/v1/shipments/FS1/tracking",
        json={"message": "Forbidden"},
        status=403,
    )
    client = make_client()
    with pytest.raises(AuthenticationError, match="Forbidden"):
        client.track("FS1")


@responses.activate
def test_error_404_shipment_not_found_track():
    responses.add(
        responses.GET,
        f"{BASE_URL}/v1/shipments/FS000000000/tracking",
        json={"message": "Not found"},
        status=404,
    )
    client = make_client()
    with pytest.raises(ShipmentNotFound, match="AWB FS000000000 not found"):
        client.track("FS000000000")


@responses.activate
def test_error_404_shipment_not_found_cancel():
    responses.add(
        responses.DELETE,
        f"{BASE_URL}/v1/shipments/FS000000000",
        json={"message": "Not found"},
        status=404,
    )
    client = make_client()
    with pytest.raises(ShipmentNotFound, match="AWB FS000000000 not found"):
        client.cancel("FS000000000")


@responses.activate
def test_error_404_endpoint_not_found():
    responses.add(
        responses.GET,
        f"{BASE_URL}/v1/shipments",
        json={"message": "Endpoint not found"},
        status=404,
    )
    client = make_client()
    with pytest.raises(HTTPStatusError, match="HTTP 404: Endpoint not found"):
        list(client.iter_shipments())


@responses.activate
def test_error_409_conflict_error():
    responses.add(
        responses.PUT,
        f"{BASE_URL}/v1/shipments/FS1/address",
        json={"message": "Shipment already delivered"},
        status=409,
    )
    client = make_client()
    with pytest.raises(ConflictError, match="Shipment already delivered"):
        client.update_address("FS1", "New Address")


@responses.activate
def test_error_409_already_picked_up_cancellation_not_allowed():
    responses.add(
        responses.DELETE,
        f"{BASE_URL}/v1/shipments/FS1",
        json={
            "code": "ALREADY_PICKED_UP",
            "message": "Shipment already picked up",
        },
        status=409,
    )
    client = make_client()
    with pytest.raises(
        CancellationNotAllowed, match="Shipment already picked up"
    ):
        client.cancel("FS1")


@responses.activate
def test_error_422_validation_failed():
    responses.add(
        responses.POST,
        f"{BASE_URL}/v1/shipments",
        json={"errors": {"pincode": ["must be 6 digits"]}},
        status=422,
    )
    client = make_client()
    req = ShipmentRequest(
        order_id="ORD-1",
        consignee="Asha",
        phone="9876543210",
        pincode="123",
        weight_g=500,
        cod_amount=Decimal("0"),
    )
    with pytest.raises(ValidationFailed, match="pincode: must be 6 digits"):
        client.create_shipment(req, idempotency_key="idem-422")


@responses.activate
def test_error_429_rate_limited_after_retries():
    for _ in range(3):
        responses.add(
            responses.GET,
            f"{BASE_URL}/v1/shipments/FS1/tracking",
            headers={"Retry-After": "2"},
            status=429,
        )
    sleeps = []
    client = make_client(sleeps=sleeps)

    with pytest.raises(RateLimited, match="retry after 2.0s"):
        client.track("FS1")

    assert len(responses.calls) == 3
    assert sleeps == [2.0, 2.0]


@responses.activate
def test_error_500_server_error():
    responses.add(
        responses.GET,
        f"{BASE_URL}/v1/shipments/FS1/tracking",
        json={"message": "Internal error"},
        status=500,
    )
    client = make_client()
    with pytest.raises(ServerError, match="Internal error"):
        client.track("FS1")
    assert len(responses.calls) == 1


@responses.activate
def test_error_502_server_error_after_retries():
    for _ in range(3):
        responses.add(
            responses.GET,
            f"{BASE_URL}/v1/shipments/FS1/tracking",
            json={"message": "Bad gateway"},
            status=502,
        )
    sleeps = []
    client = make_client(sleeps=sleeps)
    with pytest.raises(ServerError, match="Bad gateway"):
        client.track("FS1")
    assert len(responses.calls) == 3
    assert len(sleeps) == 2


@responses.activate
def test_error_503_server_error_after_retries():
    for _ in range(3):
        responses.add(
            responses.GET,
            f"{BASE_URL}/v1/shipments/FS1/tracking",
            json={"message": "Service unavailable"},
            status=503,
        )
    sleeps = []
    client = make_client(sleeps=sleeps)
    with pytest.raises(ServerError, match="Service unavailable"):
        client.track("FS1")
    assert len(responses.calls) == 3
    assert len(sleeps) == 2


# ---------------------------------------------------------------------------
# 3. Timeout, ConnectionError, and Retry behavior with injected sleep
# ---------------------------------------------------------------------------


@responses.activate
def test_timeout_retried_then_raises_upstream_timeout():
    for _ in range(3):
        responses.add(
            responses.GET,
            f"{BASE_URL}/v1/shipments/FS1/tracking",
            body=requests.exceptions.Timeout("timed out"),
        )
    sleeps = []
    client = make_client(sleeps=sleeps)

    with pytest.raises(UpstreamTimeout):
        client.track("FS1")

    assert len(responses.calls) == 3
    assert sleeps == [0.1, 0.2]


@responses.activate
def test_connection_error_retried_then_raises_upstream_unavailable():
    for _ in range(3):
        responses.add(
            responses.GET,
            f"{BASE_URL}/v1/shipments/FS1/tracking",
            body=requests.exceptions.ConnectionError("refused"),
        )
    sleeps = []
    client = make_client(sleeps=sleeps)

    with pytest.raises(UpstreamUnavailable):
        client.track("FS1")

    assert len(responses.calls) == 3
    assert sleeps == [0.1, 0.2]


@responses.activate
def test_retry_sequence_503_503_200():
    responses.add(
        responses.GET,
        f"{BASE_URL}/v1/shipments/FS123/tracking",
        status=503,
    )
    responses.add(
        responses.GET,
        f"{BASE_URL}/v1/shipments/FS123/tracking",
        status=503,
    )
    responses.add(
        responses.GET,
        f"{BASE_URL}/v1/shipments/FS123/tracking",
        json={"awb": "FS123", "status": "DELIVERED", "events": []},
        status=200,
    )
    sleeps = []
    client = make_client(sleeps=sleeps)

    tracking = client.track("FS123")

    assert tracking.status == "DELIVERED"
    assert len(responses.calls) == 3
    assert sleeps == [0.1, 0.2]


@responses.activate
def test_no_retry_on_404():
    responses.add(
        responses.GET,
        f"{BASE_URL}/v1/shipments/FS404/tracking",
        status=404,
    )
    sleeps = []
    client = make_client(sleeps=sleeps)

    with pytest.raises(ShipmentNotFound):
        client.track("FS404")

    assert len(responses.calls) == 1
    assert sleeps == []


@responses.activate
def test_post_without_idempotency_key_is_not_retried():
    responses.add(
        responses.POST,
        f"{BASE_URL}/v1/shipments",
        json={"message": "Unavailable"},
        status=503,
    )
    sleeps = []
    client = make_client(sleeps=sleeps)

    with pytest.raises(ServerError):
        client.post("/v1/shipments", json={"order_id": "ORD-1"})

    assert len(responses.calls) == 1
    assert sleeps == []


@responses.activate
def test_retry_after_header_honored():
    responses.add(
        responses.GET,
        f"{BASE_URL}/v1/shipments/FS1/tracking",
        headers={"Retry-After": "4"},
        status=429,
    )
    responses.add(
        responses.GET,
        f"{BASE_URL}/v1/shipments/FS1/tracking",
        json={"awb": "FS1", "status": "IN_TRANSIT", "events": []},
        status=200,
    )
    sleeps = []
    client = make_client(sleeps=sleeps)

    tracking = client.track("FS1")

    assert tracking.awb == "FS1"
    assert len(responses.calls) == 2
    assert sleeps == [4.0]


# ---------------------------------------------------------------------------
# 4. Pagination across 3 pages
# ---------------------------------------------------------------------------


@responses.activate
def test_pagination_across_3_pages():
    responses.add(
        responses.GET,
        f"{BASE_URL}/v1/shipments",
        json={
            "items": [
                {"awb": "FS1", "status": "IN_TRANSIT", "eta": "2026-12-20"},
                {"awb": "FS2", "status": "IN_TRANSIT", "eta": "2026-12-21"},
            ],
            "next_page": 2,
        },
        status=200,
    )
    responses.add(
        responses.GET,
        f"{BASE_URL}/v1/shipments",
        json={
            "items": [
                {"awb": "FS3", "status": "IN_TRANSIT", "eta": "2026-12-22"},
                {"awb": "FS4", "status": "IN_TRANSIT", "eta": "2026-12-23"},
            ],
            "next_page": 3,
        },
        status=200,
    )
    responses.add(
        responses.GET,
        f"{BASE_URL}/v1/shipments",
        json={
            "items": [
                {"awb": "FS5", "status": "IN_TRANSIT", "eta": "2026-12-24"},
            ],
            "next_page": None,
        },
        status=200,
    )
    client = make_client()

    awbs = [s.awb for s in client.iter_shipments(page_size=2)]

    assert awbs == ["FS1", "FS2", "FS3", "FS4", "FS5"]
    assert len(responses.calls) == 3
    assert responses.calls[0].request.params["page"] == "1"
    assert responses.calls[1].request.params["page"] == "2"
    assert responses.calls[2].request.params["page"] == "3"


@responses.activate
def test_pagination_with_status_filter_across_3_pages():
    for page_num, next_page in ((1, 2), (2, 3), (3, None)):
        responses.add(
            responses.GET,
            f"{BASE_URL}/v1/shipments",
            json={
                "items": [
                    {
                        "awb": f"FS{page_num}",
                        "status": "IN_TRANSIT",
                        "eta": "2026-12-20",
                    }
                ],
                "next_page": next_page,
            },
            status=200,
        )
    client = make_client()

    shipments = list(client.iter_shipments(status="IN_TRANSIT", page_size=1))

    assert [s.awb for s in shipments] == ["FS1", "FS2", "FS3"]
    for call in responses.calls:
        assert call.request.params["status"] == "IN_TRANSIT"


# ---------------------------------------------------------------------------
# 5. Token never appears in log output (caplog)
# ---------------------------------------------------------------------------


@responses.activate
def test_token_never_appears_in_log_output_on_success(caplog):
    responses.add(
        responses.GET,
        f"{BASE_URL}/v1/shipments/FS1/tracking",
        json={"awb": "FS1", "status": "IN_TRANSIT", "events": []},
        status=200,
    )
    client = make_client()

    with caplog.at_level(logging.INFO, logger="courier_client.client"):
        client.track("FS1")

    assert SECRET_TOKEN not in caplog.text
    assert "method=GET" in caplog.text
    assert "path=/v1/shipments/FS1/tracking" in caplog.text
    assert "status=200" in caplog.text


@responses.activate
def test_token_never_appears_in_log_output_on_error_and_retry(caplog):
    responses.add(
        responses.GET,
        f"{BASE_URL}/v1/shipments/FS1/tracking",
        status=503,
    )
    responses.add(
        responses.GET,
        f"{BASE_URL}/v1/shipments/FS1/tracking",
        json={"message": "Invalid token"},
        status=401,
    )
    client = make_client()

    with caplog.at_level(logging.INFO, logger="courier_client.client"):
        with pytest.raises(AuthenticationError):
            client.track("FS1")

    assert SECRET_TOKEN not in caplog.text
    assert "status=503" in caplog.text
    assert "status=401" in caplog.text
