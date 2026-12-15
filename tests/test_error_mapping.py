
import pytest
import requests
from unittest.mock import Mock

from courier_client.client import FastShipClient
from courier_client.errors import (
    BadRequest,
    AuthenticationError,
    ShipmentNotFound,
    ConflictError,
    CancellationNotAllowed,
    ValidationFailed,
    RateLimited,
    ServerError,
    UpstreamTimeout,
    UpstreamUnavailable,
    HTTPClientError,
    HTTPStatusError,
)


@pytest.fixture
def client():
    return FastShipClient(
        base_url="https://api.fastship.test",
        token="test-token"
    )


def make_response(status_code, data=None, headers=None):
    """
    Create a fake HTTP response.
    No actual network request is made.
    """
    response = Mock()

    response.status_code = status_code
    response.headers = headers or {}

    if data is None:
        response.json.return_value = {}

    elif isinstance(data, Exception):
        response.json.side_effect = data

    else:
        response.json.return_value = data

    return response


# --------------------------------------------------
# 1. Successful response
# --------------------------------------------------

def test_successful_response(client):
    response = make_response(200, {"message": "Success"})

    client.session.request = Mock(return_value=response)

    result = client.get("/v1/test")

    assert result.status_code == 200
    client.session.request.assert_called_once()


# --------------------------------------------------
# 2. HTTP 400 -> BadRequest
# --------------------------------------------------

def test_400_bad_request(client):
    response = make_response(
        400,
        {"message": "Invalid request"}
    )

    client.session.request = Mock(return_value=response)

    with pytest.raises(BadRequest, match="Invalid request"):
        client.get("/v1/test")


# --------------------------------------------------
# 3. HTTP 401 and 403 -> AuthenticationError
# --------------------------------------------------

@pytest.mark.parametrize("status_code", [401, 403])
def test_authentication_errors(client, status_code):
    response = make_response(
        status_code,
        {"message": "Authentication failed"}
    )

    client.session.request = Mock(return_value=response)

    with pytest.raises(AuthenticationError):
        client.get("/v1/test")


# --------------------------------------------------
# 4. HTTP 404 -> ShipmentNotFound
# --------------------------------------------------

def test_404_shipment_not_found(client):
    response = make_response(
        404,
        {"message": "Shipment not found"}
    )

    client.session.request = Mock(return_value=response)

    with pytest.raises(ShipmentNotFound) as exc_info:
        client.get(
            "/v1/shipments/FS123456789/tracking",
            awb="FS123456789"
        )

    assert exc_info.value.awb == "FS123456789"


def test_404_shipments_collection_is_endpoint_error(client):
    response = make_response(
        404,
        {"message": "Route not found"}
    )

    client.session.request = Mock(return_value=response)

    with pytest.raises(HTTPStatusError, match="HTTP 404: Route not found") as exc_info:
        client.get("/v1/shipments")

    assert exc_info.value.status_code == 404


# --------------------------------------------------
# 5. HTTP 409 -> ConflictError
# --------------------------------------------------

def test_409_conflict(client):
    response = make_response(
        409,
        {"message": "Resource conflict"}
    )

    client.session.request = Mock(return_value=response)

    with pytest.raises(ConflictError) as exc_info:
        client.get("/v1/test")

    assert not isinstance(
        exc_info.value,
        CancellationNotAllowed
    )


# --------------------------------------------------
# 6. HTTP 409 ALREADY_PICKED_UP
#    -> CancellationNotAllowed
# --------------------------------------------------

def test_409_cancellation_not_allowed(client):
    response = make_response(
        409,
        {
            "code": "ALREADY_PICKED_UP",
            "message": "Shipment already picked up"
        }
    )

    client.session.request = Mock(return_value=response)

    with pytest.raises(CancellationNotAllowed):
        client.delete(
            "/v1/shipments/FS123456789",
            awb="FS123456789"
        )


# --------------------------------------------------
# 7. HTTP 422 -> ValidationFailed
# --------------------------------------------------

def test_422_validation_failed(client):
    response = make_response(
        422,
        {
            "errors": {
                "phone": ["must be 10 digits"],
                "pincode": ["must be 6 digits"]
            }
        }
    )

    client.session.request = Mock(return_value=response)

    with pytest.raises(ValidationFailed) as exc_info:
        client.post("/v1/shipments")

    error = exc_info.value

    assert error.field_errors == {
        "phone": ["must be 10 digits"],
        "pincode": ["must be 6 digits"]
    }

    assert "phone: must be 10 digits" in str(error)


# --------------------------------------------------
# 8. HTTP 429 -> RateLimited
# --------------------------------------------------

def test_429_rate_limited(client):
    response = make_response(
        429,
        {"message": "Too many requests"},
        headers={"Retry-After": "30"}
    )

    client.session.request = Mock(return_value=response)

    with pytest.raises(RateLimited) as exc_info:
        client.get("/v1/test")

    assert exc_info.value.retry_after == 30


# --------------------------------------------------
# 9. HTTP 500, 502, 503, 504 -> ServerError
# --------------------------------------------------

@pytest.mark.parametrize(
    "status_code",
    [500, 502, 503, 504]
)
def test_server_errors(client, status_code):
    response = make_response(
        status_code,
        {"message": "Internal server error"}
    )

    client.session.request = Mock(return_value=response)

    with pytest.raises(ServerError):
        client.get("/v1/test")


# --------------------------------------------------
# 10. Invalid JSON in server error response
# --------------------------------------------------

def test_invalid_json_does_not_crash(client):
    response = make_response(
        500,
        ValueError("Invalid JSON")
    )

    client.session.request = Mock(return_value=response)

    with pytest.raises(ServerError):
        client.get("/v1/test")


# --------------------------------------------------
# 11. Timeout -> UpstreamTimeout
# --------------------------------------------------

def test_timeout(client):
    client.session.request = Mock(
        side_effect=requests.exceptions.Timeout
    )

    with pytest.raises(UpstreamTimeout):
        client.get("/v1/test")


# --------------------------------------------------
# 12. Connection error -> UpstreamUnavailable
# --------------------------------------------------

def test_connection_error(client):
    client.session.request = Mock(
        side_effect=requests.exceptions.ConnectionError
    )

    with pytest.raises(UpstreamUnavailable):
        client.get("/v1/test")


# --------------------------------------------------
# 13. Other Requests exceptions -> HTTPClientError
# --------------------------------------------------

def test_other_request_exception(client):
    client.session.request = Mock(
        side_effect=requests.exceptions.RequestException
    )

    with pytest.raises(HTTPClientError):
        client.get("/v1/test")


# --------------------------------------------------
# 14. Unexpected HTTP status -> HTTPStatusError
# --------------------------------------------------

def test_unexpected_status_code(client):
    response = make_response(
        418,
        {"message": "Unexpected response"}
    )

    client.session.request = Mock(return_value=response)

    with pytest.raises(HTTPStatusError) as exc_info:
        client.get("/v1/test")

    assert exc_info.value.status_code == 418


# --------------------------------------------------
# 15. HTTP 204 -> No JSON parsing
# --------------------------------------------------

def test_204_does_not_parse_json(client):
    response = make_response(204)

    client.session.request = Mock(return_value=response)

    result = client.delete("/v1/shipments/FS123456789")

    assert result.status_code == 204
    response.json.assert_not_called()
