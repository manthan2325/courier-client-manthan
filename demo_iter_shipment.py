from unittest.mock import Mock

from courier_client.client import FastShipClient


def make_mock_response(payload):
    response = Mock()
    response.status_code = 200
    response.json.return_value = payload
    return response


def main():
    client = FastShipClient(
        base_url="https://api.example.com",
        token="demo-token",
    )

    page_1 = make_mock_response({
        "items": [
            {"awb": "FS100001", "status": "IN_TRANSIT", "eta": "2026-12-20"},
            {"awb": "FS100002", "status": "IN_TRANSIT", "eta": "2026-12-21"},
        ],
        "next_page": 2,
    })
    page_2 = make_mock_response({
        "items": [
            {"awb": "FS100003", "status": "IN_TRANSIT", "eta": "2026-12-22"},
        ],
        "next_page": None,
    })

    client.get = Mock(side_effect=[page_1, page_2])

    count = 0
    try:
        for shipment in client.iter_shipments(
            status="IN_TRANSIT",
            page_size=2,
        ):
            count += 1
            print(
                f"{count}: {shipment.awb} | "
                f"{shipment.status} | {shipment.eta} | "
                f"type={type(shipment).__name__}"
            )

        print(f"Total shipments returned: {count}")
    finally:
        client.close()


if __name__ == "__main__":
    main()
