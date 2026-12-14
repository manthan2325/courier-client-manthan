
import os
import requests
from dotenv import load_dotenv
from datetime import date
from .models import ShipmentRequest, Shipment
from .errors import (
    ConfigurationError,
    HTTPClientError,
    HTTPTimeoutError,
    HTTPConnectionFailure,
    HTTPResponseError,
    HTTPStatusError
)

class FastShipClient:

    USER_AGENT = "courier-client/0.1.0"

    def __init__(
        self,
        base_url,
        token=None,
        timeout=(3.05, 10)
    ):

        # Validate base URL
        if not base_url:
            raise ValueError("base_url is required")

        # Read token from environment if not provided
        if token is None:
            token = os.getenv("FASTSHIP_TOKEN")

        if not token or not token.strip():
            raise ValueError(
                "Token must be provided or set in FASTSHIP_TOKEN"
            )

        # Store client configuration
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

        # Create one reusable HTTP session
        self.session = requests.Session()

        # Configure default headers
        self.session.headers.update({
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "User-Agent": self.USER_AGENT
        })

    @classmethod
    def from_env(cls):

        load_dotenv()

        # Read configuration from environment variables
        base_url = os.getenv("FASTSHIP_BASE_URL")
        token = os.getenv("FASTSHIP_TOKEN")

        if not base_url:
            raise ValueError("FASTSHIP_BASE_URL is not set")

        if not token:
            raise ValueError("FASTSHIP_TOKEN is not set")

        return cls(
            base_url=base_url,
            token=token
        )

    @property
    def authorization_display(self):
        """
        Return a masked version of the Authorization header.
        Never use this value for actual HTTP requests.
        """
        return "Bearer ********"

    def request(self, method, endpoint, **kwargs):

        # Construct the complete URL
        url = f"{self.base_url}/{endpoint.lstrip('/')}"

        # Apply default timeout unless caller overrides it
        kwargs.setdefault("timeout", self.timeout)

        # Send request using the reusable session

        try:
            return self.session.request(
                        method=method,
                        url=url,
                        **kwargs
                    )
        except requests.exceptions.Timeout as exc:
            raise HTTPTimeoutError(
                "The value is not correct"
            ) from exc
        except requests.exceptions.ConnectionError as exc:
            raise HTTPConnectionFailure(
                "Unable to connect to FastShip Server"
            ) from exc
        except requests.exceptions.RequestException as exc:
            raise HTTPClientError(
                "Unexpected client error"
            ) from exc

    def get(self, endpoint, **kwargs):
        return self.request("GET", endpoint, **kwargs)

    def post(self, endpoint, **kwargs):
        return self.request("POST", endpoint, **kwargs)

    def create_shipment(
        self,
        request : ShipmentRequest,
        idempotency_key : str
    ) -> Shipment:
        if not isinstance(request, ShipmentRequest):
            raise TypeError(
                "request must be a ShipmentRequest object"
            )

        # Validate idempotency key
        if not idempotency_key or not idempotency_key.strip():
            raise ValueError(
                "idempotency_key is required"
            )

        payload = {
            "order_id": request.order_id,
            "consignee": request.consignee,
            "phone": request.phone,
            "pincode": request.pincode,
            "weight_g": request.weight_g,
            "cod_amount": str(request.cod_amount)
        }
        headers = {
            "Idempotency-Key": idempotency_key
        }
        response = self.post(
            "/V1/Shipments",
            json = payload,
            headers = headers
        )
        if response.status_code != 201:
            raise HTTPStatusError(
                response.status_code,
                "Expected HTTP 201 Created"
            )
        try:
            data = response.json()

        except ValueError as exc:

            raise HTTPResponseError(
                "Server returned invalid JSON"
            ) from exc

        if not isinstance(data, dict):
            raise HTTPResponseError(
                "Shipment response must be a JSON object"
            )

        required_fields = ("awb", "status", "eta")

        if any(
            field not in data or not isinstance(data[field], str)
            for field in required_fields
        ):
            raise HTTPResponseError(
                "Shipment response is missing valid required fields"
            )
        try:
            eta = date.fromisoformat(data["eta"])

        except ValueError as exc:

            raise HTTPResponseError(
                "Invalid ETA date format"
            ) from exc

        # Create and return Shipment object
        return Shipment(
            awb=data["awb"],
            status=data["status"],
            eta=eta
        )


    def close(self):
        self.session.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def __repr__(self):
        return (
            f"FastShipClient("
            f"base_url='{self.base_url}', "
            f"token='********', "
            f"timeout={self.timeout}"
            f")"
        )
