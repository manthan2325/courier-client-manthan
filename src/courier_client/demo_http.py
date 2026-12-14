import logging

from .http_client import HTTPClient
from .errors import HTTPClientError


logging.basicConfig(
    level=logging.WARNING,
    format="%(levelname)s: %(message)s"
)


def main():

    try:

        with HTTPClient() as client:

           

            r = client.get("/status/404")

            client.validate_status(r, 404)

            print(r.status_code, r.ok)


            h = client.get(
                "/headers",
                headers={
                    "X-Client": "courier-sdk/0.1"
                }
            )

            client.validate_status(h, 200)

            
            header_data = client.parse_json(h)

            print(
                header_data["headers"]["X-Client"]
            )


            p = client.post(
                "/post",
                json={
                    "awb": "AWB1"
                }
            )

            client.validate_status(p, 200)

            response_data = client.parse_json(p)

            print(response_data["json"])


    except HTTPClientError as exc:

        print(f"HTTP Client Error: {exc}")


if __name__ == "__main__":
    main()