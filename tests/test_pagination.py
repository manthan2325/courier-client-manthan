
from datetime import date
from unittest.mock import Mock

import pytest

from courier_client.client import FastShipClient
from courier_client.models import Shipment
from courier_client.errors import HTTPResponseError


@pytest.fixture
def client():
    """Create a FastShipClient for testing."""
    client = FastShipClient(
        base_url="https://test-fastship.com",
        token="test-token"
    )

    yield client

    client.close()


def make_response(data):
    """Create a mocked HTTP response."""
    response = Mock()
    response.status_code = 200
    response.json.return_value = data
    return response


# --------------------------------------------------
# Test 1: Multiple pages
# --------------------------------------------------

def test_iter_shipments_multiple_pages(client):
    page1 = make_response({
        "items": [
            {
                "awb": "FS1",
                "status": "IN_TRANSIT",
                "eta": "2026-12-20"
            },
            {
                "awb": "FS2",
                "status": "IN_TRANSIT",
                "eta": "2026-12-21"
            }
        ],
        "next_page": 2
    })

    page2 = make_response({
        "items": [
            {
                "awb": "FS3",
                "status": "IN_TRANSIT",
                "eta": "2026-12-22"
            }
        ],
        "next_page": None
    })

    client.get = Mock(side_effect=[page1, page2])

    shipments = list(
        client.iter_shipments(
            status="IN_TRANSIT",
            page_size=2
        )
    )

    assert len(shipments) == 3

    assert [s.awb for s in shipments] == [
        "FS1",
        "FS2",
        "FS3"
    ]

    assert all(
        isinstance(s, Shipment)
        for s in shipments
    )

    assert shipments[0].eta == date(2026, 12, 20)

    # Verify that both pages were requested.
    assert client.get.call_count == 2

    # Verify first page parameters.
    assert client.get.call_args_list[0].kwargs["params"] == {
        "page": 1,
        "page_size": 2,
        "status": "IN_TRANSIT"
    }

    # Verify second page parameters.
    assert client.get.call_args_list[1].kwargs["params"] == {
        "page": 2,
        "page_size": 2,
        "status": "IN_TRANSIT"
    }


# --------------------------------------------------
# Test 2: Only one page
# --------------------------------------------------

def test_iter_shipments_single_page(client):
    response = make_response({
        "items": [
            {
                "awb": "FS1",
                "status": "DELIVERED",
                "eta": "2026-12-20"
            }
        ],
        "next_page": None
    })

    client.get = Mock(return_value=response)

    shipments = list(client.iter_shipments())

    assert len(shipments) == 1
    assert shipments[0].awb == "FS1"

    # No second request should be made.
    assert client.get.call_count == 1


# --------------------------------------------------
# Test 3: Empty page
# --------------------------------------------------

def test_iter_shipments_empty_page(client):
    response = make_response({
        "items": [],
        "next_page": None
    })

    client.get = Mock(return_value=response)

    shipments = list(client.iter_shipments())

    assert shipments == []
    assert client.get.call_count == 1


# --------------------------------------------------
# Test 4: No status filter
# --------------------------------------------------

def test_iter_shipments_without_status(client):
    response = make_response({
        "items": [
            {
                "awb": "FS1",
                "status": "DELIVERED",
                "eta": "2026-12-20"
            }
        ],
        "next_page": None
    })

    client.get = Mock(return_value=response)

    list(client.iter_shipments(page_size=50))

    assert client.get.call_args.kwargs["params"] == {
        "page": 1,
        "page_size": 50
    }


# --------------------------------------------------
# Test 5: Generator is lazy
# --------------------------------------------------

def test_iter_shipments_is_lazy(client):
    response = make_response({
        "items": [
            {
                "awb": "FS1",
                "status": "IN_TRANSIT",
                "eta": "2026-12-20"
            }
        ],
        "next_page": None
    })

    client.get = Mock(return_value=response)

    generator = client.iter_shipments()

    # Creating the generator must not send a request.
    client.get.assert_not_called()

    # The first iteration starts execution.
    shipment = next(generator)

    assert shipment.awb == "FS1"
    client.get.assert_called_once()


# --------------------------------------------------
# Test 6: Invalid page size
# --------------------------------------------------

@pytest.mark.parametrize(
    "page_size",
    [0, -1, 1.5, "10", True]
)
def test_iter_shipments_invalid_page_size(client, page_size):

    with pytest.raises(ValueError):
        list(
            client.iter_shipments(
                page_size=page_size
            )
        )


# --------------------------------------------------
# Test 7: Invalid status
# --------------------------------------------------

@pytest.mark.parametrize(
    "status",
    ["", "   ", 123]
)
def test_iter_shipments_invalid_status(client, status):

    with pytest.raises(ValueError):
        list(
            client.iter_shipments(
                status=status
            )
        )


# --------------------------------------------------
# Test 8: Invalid JSON response
# --------------------------------------------------

def test_iter_shipments_invalid_json(client):
    response = Mock()

    response.json.side_effect = ValueError(
        "Invalid JSON"
    )

    client.get = Mock(return_value=response)

    with pytest.raises(HTTPResponseError):
        list(client.iter_shipments())


# --------------------------------------------------
# Test 9: Invalid response structure
# --------------------------------------------------

def test_iter_shipments_invalid_response_structure(client):
    response = make_response([
        {"awb": "FS1"}
    ])

    client.get = Mock(return_value=response)

    with pytest.raises(HTTPResponseError):
        list(client.iter_shipments())


# --------------------------------------------------
# Test 10: Invalid next_page
# --------------------------------------------------

@pytest.mark.parametrize(
    "next_page",
    [0, -1, "2", True]
)
def test_iter_shipments_invalid_next_page(client, next_page):
    response = make_response({
        "items": [],
        "next_page": next_page
    })

    client.get = Mock(return_value=response)

    with pytest.raises(HTTPResponseError):
        list(client.iter_shipments())
