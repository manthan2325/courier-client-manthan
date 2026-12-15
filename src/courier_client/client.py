
import os
import time
import uuid
import logging
import requests
from typing import Iterator

from datetime import date, datetime
from urllib.parse import quote, unquote
from requests.exceptions import Timeout, ConnectionError

from .logging_utils import SensitiveDataFilter
from .retry import RetryPolicy
from .models import (
    ShipmentRequest,
    Shipment,
    TrackingEvent,
    Tracking
)

from .errors import (
    ConfigurationError,
    HTTPClientError,
    HTTPTimeoutError,
    HTTPConnectionFailure,
    HTTPResponseError,
    HTTPStatusError,
    ShipmentNotFound,
    CancellationNotAllowed,
    BadRequest,
    AuthenticationError,
    ConflictError,
    ValidationFailed,
    RateLimited,
    ServerError,
    UpstreamTimeout,
    UpstreamUnavailable
)


logger = logging.getLogger(__name__)
logger.addFilter(SensitiveDataFilter())


class FastShipClient:

    USER_AGENT = "courier-client/0.1.0"

    def __init__(
        self,
        base_url,
        token=None,
        timeout=(3.05, 10),
        retry_policy=None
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

        # Configure retry policy
        self.retry_policy = retry_policy or RetryPolicy()

    @classmethod
    def from_env(cls):

        from dotenv import load_dotenv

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

    def get(self, endpoint, expected_status=(200,), **kwargs):
        return self._request(
            "GET",
            endpoint,
            expected_status,
            **kwargs
        )

    def post(self, endpoint, expected_status=(200, 201), **kwargs):
        return self._request(
            "POST",
            endpoint,
            expected_status,
            **kwargs
        )

    def put(self, endpoint, expected_status=(200,), **kwargs):
        return self._request(
            "PUT",
            endpoint,
            expected_status,
            **kwargs
        )

    def delete(self, endpoint, expected_status=(204,), **kwargs):
        return self._request(
            "DELETE",
            endpoint,
            expected_status,
            **kwargs
        )

    def create_shipment(
        self,
        request: ShipmentRequest,
        idempotency_key: str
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
            "/v1/shipments",
            expected_status=(201,),
            json=payload,
            headers=headers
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

        return Shipment(
            awb=data["awb"],
            status=data["status"],
            eta=eta
        )

    def track(self, awb: str) -> Tracking:

        if not isinstance(awb, str) or not awb.strip():
            raise ValueError("awb must be non empty string")

        safe_awb = quote(awb.strip(), safe="")
        endpoint = f"/v1/shipments/{safe_awb}/tracking"

        response = self.get(
            endpoint,
            expected_status=(200,),
            awb=awb.strip()
        )

        try:
            data = response.json()

        except ValueError as exc:
            raise HTTPResponseError(
                "Server returned invalid JSON"
            ) from exc

        if not isinstance(data, dict):
            raise HTTPResponseError(
                "Tracking response must be a JSON object"
            )

        if (
            not isinstance(data.get("awb"), str)
            or not data["awb"].strip()
            or not isinstance(data.get("status"), str)
            or not data["status"].strip()
            or not isinstance(data.get("events"), list)
        ):
            raise HTTPResponseError(
                "Invalid tracking response structure"
            )

        events = []

        for event in data["events"]:

            if not isinstance(event, dict):
                raise HTTPResponseError(
                    "Each tracking must be a JSON Object"
                )

            ts = event.get("ts")
            location = event.get("location")
            note = event.get("note")

            if not all(
                isinstance(value, str) and value.strip()
                for value in (ts, location, note)
            ):
                raise HTTPResponseError(
                    "Tracking event has missing or invalid fields"
                )

            try:
                timestamp = datetime.fromisoformat(
                    ts.replace("Z", "+00:00")
                )

            except ValueError as exc:
                raise HTTPResponseError(
                    "Invalid tracking event timestamp"
                ) from exc

            events.append(
                TrackingEvent(
                    ts=timestamp,
                    location=location,
                    note=note
                )
            )

        if events:
            latest_event = max(
                events,
                key=lambda event: event.ts
            )

            last_event = (
                f"{latest_event.note} at {latest_event.location}"
            )

        else:
            last_event = "No tracking events available"

        return Tracking(
            awb=data["awb"],
            status=data["status"],
            events=events,
            last_event=last_event
        )

    def update_address(self, awb: str, address: str) -> bool:

        if not isinstance(awb, str) or not awb.strip():
            raise ValueError("awb must be a non empty string")

        if not isinstance(address, str) or not address.strip():
            raise ValueError("address must be a non-empty string")

        safe_awb = quote(awb.strip(), safe="")

        endpoint = f"/v1/shipments/{safe_awb}/address"

        self.put(
            endpoint,
            expected_status=(200,),
            awb=awb.strip(),
            json={"address": address.strip()}
        )

        return True

    def cancel(self, awb: str) -> bool:

        if not isinstance(awb, str) or not awb.strip():
            raise ValueError("AWB String must be non empty")

        safe_awb = quote(awb.strip(), safe="")

        endpoint = f"/v1/shipments/{safe_awb}"

        self.delete(
            endpoint,
            expected_status=(204,),
            awb=awb.strip()
        )

        return True

    def _request(
        self,
        method,
        endpoint,
        expected_status,
        *,
        awb=None,
        **kwargs
    ):

        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        path = f"/{endpoint.lstrip('/')}"
        request_id = uuid.uuid4().hex[:12]

        kwargs.setdefault("timeout", self.timeout)

        request_headers = kwargs.get("headers") or {}

        # Maximum 3 total attempts
        for attempt in range(
            1,
            self.retry_policy.max_attempts + 1
        ):
            start_time = time.perf_counter()

            try:
                response = self.session.request(
                    method=method,
                    url=url,
                    **kwargs
                )

            except Timeout as exc:
                duration_ms = (time.perf_counter() - start_time) * 1000.0
                logger.info(
                    "request_id=%s attempt=%s method=%s path=%s status=TIMEOUT duration_ms=%.2f",
                    request_id, attempt, method, path, duration_ms
                )

                should_retry = self.retry_policy.should_retry(
                    attempt=attempt,
                    method=method,
                    headers=request_headers,
                    exception=exc
                )

                if should_retry:
                    delay = self.retry_policy.wait(attempt)
                    logger.info("waiting %.2fs", delay)
                    continue

                raise UpstreamTimeout(
                    "The request timed out"
                ) from exc

            except ConnectionError as exc:
                duration_ms = (time.perf_counter() - start_time) * 1000.0
                logger.info(
                    "request_id=%s attempt=%s method=%s path=%s status=CONNECTION_ERROR duration_ms=%.2f",
                    request_id, attempt, method, path, duration_ms
                )

                should_retry = self.retry_policy.should_retry(
                    attempt=attempt,
                    method=method,
                    headers=request_headers,
                    exception=exc
                )

                if should_retry:
                    delay = self.retry_policy.wait(attempt)
                    logger.info("waiting %.2fs", delay)
                    continue

                raise UpstreamUnavailable(
                    "Unable to connect to the server"
                ) from exc

            except requests.exceptions.RequestException as exc:
                duration_ms = (time.perf_counter() - start_time) * 1000.0
                logger.info(
                    "request_id=%s attempt=%s method=%s path=%s status=ERROR duration_ms=%.2f",
                    request_id, attempt, method, path, duration_ms
                )

                raise HTTPClientError(
                    "Unexpected HTTP client error"
                ) from exc

            duration_ms = (time.perf_counter() - start_time) * 1000.0
            status = response.status_code

            logger.info(
                "request_id=%s attempt=%s method=%s path=%s status=%s duration_ms=%.2f",
                request_id, attempt, method, path, status, duration_ms
            )

            # Return successful responses immediately
            if status in expected_status:
                return response

            # Check whether HTTP failure can be retried
            retry_after = response.headers.get("Retry-After")

            should_retry = self.retry_policy.should_retry(
                attempt=attempt,
                method=method,
                headers=request_headers,
                status_code=status
            )

            if should_retry:

                delay = self.retry_policy.wait(
                    attempt,
                    retry_after=retry_after
                )

                logger.info("waiting %.2fs", delay)
                continue

            # Safely parse error response
            try:
                data = response.json()

            except ValueError:
                data = {}

            if not isinstance(data, dict):
                data = {}

            # Map HTTP status codes to exceptions

            if status == 400:
                raise BadRequest(
                    data.get("message", "Bad request")
                )

            if status in (401, 403):
                raise AuthenticationError(
                    data.get("message", "Authentication failed")
                )

            if status == 404:
                missing_awb = awb
                if missing_awb is None:
                    path_parts = unquote(endpoint).strip("/").split("/")
                    try:
                        shipments_index = path_parts.index("shipments")
                    except ValueError:
                        shipments_index = -1

                    if shipments_index >= 0 and shipments_index + 1 < len(path_parts):
                        missing_awb = path_parts[shipments_index + 1]

                if missing_awb:
                    raise ShipmentNotFound(missing_awb)

                raise HTTPStatusError(
                    status,
                    data.get("message", "Endpoint not found")
                )

            if status == 409:

                if data.get("code") == "ALREADY_PICKED_UP":
                    raise CancellationNotAllowed(
                        data.get(
                            "message",
                            "Shipment already picked up"
                        )
                    )

                raise ConflictError(
                    data.get("message", "Resource conflict")
                )

            if status == 422:
                raise ValidationFailed(
                    data.get("errors", {})
                )

            if status == 429:

                try:
                    retry_after_value = float(retry_after)
                except (TypeError, ValueError):
                    retry_after_value = 0

                raise RateLimited(retry_after_value)

            if status in (500, 502, 503, 504):
                raise ServerError(
                    data.get("message", "Server error")
                )

            raise HTTPStatusError(
                status,
                data.get("message", "Unexpected HTTP response")
            )
import os
import time
import uuid
import logging
import requests
from typing import Iterator

from datetime import date, datetime
from urllib.parse import quote, unquote
from requests.exceptions import Timeout, ConnectionError

from .logging_utils import SensitiveDataFilter
from .retry import RetryPolicy
from .models import (
    ShipmentRequest,
    Shipment,
    TrackingEvent,
    Tracking
)

from .errors import (
    ConfigurationError,
    HTTPClientError,
    HTTPTimeoutError,
    HTTPConnectionFailure,
    HTTPResponseError,
    HTTPStatusError,
    ShipmentNotFound,
    CancellationNotAllowed,
    BadRequest,
    AuthenticationError,
    ConflictError,
    ValidationFailed,
    RateLimited,
    ServerError,
    UpstreamTimeout,
    UpstreamUnavailable
)


logger = logging.getLogger(__name__)
logger.addFilter(SensitiveDataFilter())


class FastShipClient:

    USER_AGENT = "courier-client/0.1.0"

    def __init__(
        self,
        base_url,
        token=None,
        timeout=(3.05, 10),
        retry_policy=None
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

        # Configure retry policy
        self.retry_policy = retry_policy or RetryPolicy()

    @classmethod
    def from_env(cls):

        from dotenv import load_dotenv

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

    def get(self, endpoint, expected_status=(200,), **kwargs):
        return self._request(
            "GET",
            endpoint,
            expected_status,
            **kwargs
        )

    def post(self, endpoint, expected_status=(200, 201), **kwargs):
        return self._request(
            "POST",
            endpoint,
            expected_status,
            **kwargs
        )

    def put(self, endpoint, expected_status=(200,), **kwargs):
        return self._request(
            "PUT",
            endpoint,
            expected_status,
            **kwargs
        )

    def delete(self, endpoint, expected_status=(204,), **kwargs):
        return self._request(
            "DELETE",
            endpoint,
            expected_status,
            **kwargs
        )

    def create_shipment(
        self,
        request: ShipmentRequest,
        idempotency_key: str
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
            "/v1/shipments",
            expected_status=(201,),
            json=payload,
            headers=headers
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

        return Shipment(
            awb=data["awb"],
            status=data["status"],
            eta=eta
        )

    def track(self, awb: str) -> Tracking:

        if not isinstance(awb, str) or not awb.strip():
            raise ValueError("awb must be non empty string")

        safe_awb = quote(awb.strip(), safe="")
        endpoint = f"/v1/shipments/{safe_awb}/tracking"

        response = self.get(
            endpoint,
            expected_status=(200,),
            awb=awb.strip()
        )

        try:
            data = response.json()

        except ValueError as exc:
            raise HTTPResponseError(
                "Server returned invalid JSON"
            ) from exc

        if not isinstance(data, dict):
            raise HTTPResponseError(
                "Tracking response must be a JSON object"
            )

        if (
            not isinstance(data.get("awb"), str)
            or not data["awb"].strip()
            or not isinstance(data.get("status"), str)
            or not data["status"].strip()
            or not isinstance(data.get("events"), list)
        ):
            raise HTTPResponseError(
                "Invalid tracking response structure"
            )

        events = []

        for event in data["events"]:

            if not isinstance(event, dict):
                raise HTTPResponseError(
                    "Each tracking must be a JSON Object"
                )

            ts = event.get("ts")
            location = event.get("location")
            note = event.get("note")

            if not all(
                isinstance(value, str) and value.strip()
                for value in (ts, location, note)
            ):
                raise HTTPResponseError(
                    "Tracking event has missing or invalid fields"
                )

            try:
                timestamp = datetime.fromisoformat(
                    ts.replace("Z", "+00:00")
                )

            except ValueError as exc:
                raise HTTPResponseError(
                    "Invalid tracking event timestamp"
                ) from exc

            events.append(
                TrackingEvent(
                    ts=timestamp,
                    location=location,
                    note=note
                )
            )

        if events:
            latest_event = max(
                events,
                key=lambda event: event.ts
            )

            last_event = (
                f"{latest_event.note} at {latest_event.location}"
            )

        else:
            last_event = "No tracking events available"

        return Tracking(
            awb=data["awb"],
            status=data["status"],
            events=events,
            last_event=last_event
        )

    def update_address(self, awb: str, address: str) -> bool:

        if not isinstance(awb, str) or not awb.strip():
            raise ValueError("awb must be a non empty string")

        if not isinstance(address, str) or not address.strip():
            raise ValueError("address must be a non-empty string")

        safe_awb = quote(awb.strip(), safe="")

        endpoint = f"/v1/shipments/{safe_awb}/address"

        self.put(
            endpoint,
            expected_status=(200,),
            awb=awb.strip(),
            json={"address": address.strip()}
        )

        return True

    def cancel(self, awb: str) -> bool:

        if not isinstance(awb, str) or not awb.strip():
            raise ValueError("AWB String must be non empty")

        safe_awb = quote(awb.strip(), safe="")

        endpoint = f"/v1/shipments/{safe_awb}"

        self.delete(
            endpoint,
            expected_status=(204,),
            awb=awb.strip()
        )

        return True

    def _request(
        self,
        method,
        endpoint,
        expected_status,
        *,
        awb=None,
        **kwargs
    ):

        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        path = f"/{endpoint.lstrip('/')}"
        request_id = uuid.uuid4().hex[:12]

        kwargs.setdefault("timeout", self.timeout)

        request_headers = kwargs.get("headers") or {}

        # Maximum 3 total attempts
        for attempt in range(
            1,
            self.retry_policy.max_attempts + 1
        ):
            start_time = time.perf_counter()

            try:
                response = self.session.request(
                    method=method,
                    url=url,
                    **kwargs
                )

            except Timeout as exc:
                duration_ms = (time.perf_counter() - start_time) * 1000.0
                logger.info(
                    "request_id=%s attempt=%s method=%s path=%s status=TIMEOUT duration_ms=%.2f",
                    request_id, attempt, method, path, duration_ms
                )

                should_retry = self.retry_policy.should_retry(
                    attempt=attempt,
                    method=method,
                    headers=request_headers,
                    exception=exc
                )

                if should_retry:
                    delay = self.retry_policy.wait(attempt)
                    logger.info("waiting %.2fs", delay)
                    continue

                raise UpstreamTimeout(
                    "The request timed out"
                ) from exc

            except ConnectionError as exc:
                duration_ms = (time.perf_counter() - start_time) * 1000.0
                logger.info(
                    "request_id=%s attempt=%s method=%s path=%s status=CONNECTION_ERROR duration_ms=%.2f",
                    request_id, attempt, method, path, duration_ms
                )

                should_retry = self.retry_policy.should_retry(
                    attempt=attempt,
                    method=method,
                    headers=request_headers,
                    exception=exc
                )

                if should_retry:
                    delay = self.retry_policy.wait(attempt)
                    logger.info("waiting %.2fs", delay)
                    continue

                raise UpstreamUnavailable(
                    "Unable to connect to the server"
                ) from exc

            except requests.exceptions.RequestException as exc:
                duration_ms = (time.perf_counter() - start_time) * 1000.0
                logger.info(
                    "request_id=%s attempt=%s method=%s path=%s status=ERROR duration_ms=%.2f",
                    request_id, attempt, method, path, duration_ms
                )

                raise HTTPClientError(
                    "Unexpected HTTP client error"
                ) from exc

            duration_ms = (time.perf_counter() - start_time) * 1000.0
            status = response.status_code

            logger.info(
                "request_id=%s attempt=%s method=%s path=%s status=%s duration_ms=%.2f",
                request_id, attempt, method, path, status, duration_ms
            )

            # Return successful responses immediately
            if status in expected_status:
                return response

            # Check whether HTTP failure can be retried
            retry_after = response.headers.get("Retry-After")

            should_retry = self.retry_policy.should_retry(
                attempt=attempt,
                method=method,
                headers=request_headers,
                status_code=status
            )

            if should_retry:

                delay = self.retry_policy.wait(
                    attempt,
                    retry_after=retry_after
                )

                logger.info("waiting %.2fs", delay)
                continue

            # Safely parse error response
            try:
                data = response.json()

            except ValueError:
                data = {}

            if not isinstance(data, dict):
                data = {}

            # Map HTTP status codes to exceptions

            if status == 400:
                raise BadRequest(
                    data.get("message", "Bad request")
                )

            if status in (401, 403):
                raise AuthenticationError(
                    data.get("message", "Authentication failed")
                )

            if status == 404:
                missing_awb = awb
                if missing_awb is None:
                    path_parts = unquote(endpoint).strip("/").split("/")
                    try:
                        shipments_index = path_parts.index("shipments")
                    except ValueError:
                        shipments_index = -1

                    if shipments_index >= 0 and shipments_index + 1 < len(path_parts):
                        missing_awb = path_parts[shipments_index + 1]

                if missing_awb:
                    raise ShipmentNotFound(missing_awb)

                raise HTTPStatusError(
                    status,
                    data.get("message", "Endpoint not found")
                )

            if status == 409:

                if data.get("code") == "ALREADY_PICKED_UP":
                    raise CancellationNotAllowed(
                        data.get(
                            "message",
                            "Shipment already picked up"
                        )
                    )

                raise ConflictError(
                    data.get("message", "Resource conflict")
                )

            if status == 422:
                raise ValidationFailed(
                    data.get("errors", {})
                )

            if status == 429:

                try:
                    retry_after_value = float(retry_after)
                except (TypeError, ValueError):
                    retry_after_value = 0

                raise RateLimited(retry_after_value)

            if status in (500, 502, 503, 504):
                raise ServerError(
                    data.get("message", "Server error")
                )

            raise HTTPStatusError(
                status,
                data.get("message", "Unexpected HTTP response")
            )

    
    def iter_shipments(
        self,
        status=None,
        page_size=100
    ) -> Iterator[Shipment]:

        # Validate page size
        if (
            not isinstance(page_size, int)
            or isinstance(page_size, bool)
            or page_size <= 0
        ):
            raise ValueError(
                "page_size must be a positive integer"
            )

        # Validate optional status
        if status is not None:
            if not isinstance(status, str) or not status.strip():
                raise ValueError(
                    "status must be a non-empty string"
                )

        # Start from the first page
        page = 1

        # Continue until the server returns next_page = null
        while page is not None:

            # Build query parameters
            params = {
                "page": page,
                "page_size": page_size
            }

            if status is not None:
                params["status"] = status

            # Request current page
            response = self.get(
                "/v1/shipments",
                expected_status=(200,),
                params=params
            )

            # Parse JSON response
            try:
                data = response.json()
                print(f"data value is : {data}")

            except ValueError as exc:
                raise HTTPResponseError(
                    "Server returned invalid JSON"
                ) from exc

            # Validate response structure
            if not isinstance(data, dict):
                raise HTTPResponseError(
                    "Shipment list response must be a JSON object"
                )

            items = data.get("items")
            next_page = data.get("next_page")

            if not isinstance(items, list):
                raise HTTPResponseError(
                    "Shipment response must contain an items list"
                )

            if (
                next_page is not None
                and (
                    not isinstance(next_page, int)
                    or isinstance(next_page, bool)
                    or next_page < 1
                )
            ):
                raise HTTPResponseError(
                    "Invalid next_page value"
                )

            # Convert each item into a Shipment object
            for item in items:

                if not isinstance(item, dict):
                    raise HTTPResponseError(
                        "Each shipment must be a JSON object"
                    )

                required_fields = ("awb", "status", "eta")

                if any(
                    field not in item
                    or not isinstance(item[field], str)
                    or not item[field].strip()
                    for field in required_fields
                ):
                    raise HTTPResponseError(
                        "Shipment is missing valid required fields"
                    )

                try:
                    eta = date.fromisoformat(item["eta"])

                except ValueError as exc:
                    raise HTTPResponseError(
                        "Invalid shipment ETA date format"
                    ) from exc

                shipment = Shipment(
                    awb=item["awb"],
                    status=item["status"],
                    eta=eta
                )

                # Yield one shipment at a time
                yield shipment

            # Move to the next page
            page = next_page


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


    
    def iter_shipments(
        self,
        status=None,
        page_size=100
    ) -> Iterator[Shipment]:

        # Validate page size
        if (
            not isinstance(page_size, int)
            or isinstance(page_size, bool)
            or page_size <= 0
        ):
            raise ValueError(
                "page_size must be a positive integer"
            )

        # Validate optional status
        if status is not None:
            if not isinstance(status, str) or not status.strip():
                raise ValueError(
                    "status must be a non-empty string"
                )

        # Start from the first page
        page = 1

        # Continue until the server returns next_page = null
        while page is not None:

            # Build query parameters
            params = {
                "page": page,
                "page_size": page_size
            }

            if status is not None:
                params["status"] = status

            # Request current page
            response = self.get(
                "/v1/shipments",
                expected_status=(200,),
                params=params
            )

            # Parse JSON response
            try:
                data = response.json()

            except ValueError as exc:
                raise HTTPResponseError(
                    "Server returned invalid JSON"
                ) from exc

            # Validate response structure
            if not isinstance(data, dict):
                raise HTTPResponseError(
                    "Shipment list response must be a JSON object"
                )

            items = data.get("items")
            next_page = data.get("next_page")

            if not isinstance(items, list):
                raise HTTPResponseError(
                    "Shipment response must contain an items list"
                )

            if (
                next_page is not None
                and (
                    not isinstance(next_page, int)
                    or isinstance(next_page, bool)
                    or next_page < 1
                )
            ):
                raise HTTPResponseError(
                    "Invalid next_page value"
                )

            # Convert each item into a Shipment object
            for item in items:

                if not isinstance(item, dict):
                    raise HTTPResponseError(
                        "Each shipment must be a JSON object"
                    )

                required_fields = ("awb", "status", "eta")

                if any(
                    field not in item
                    or not isinstance(item[field], str)
                    or not item[field].strip()
                    for field in required_fields
                ):
                    raise HTTPResponseError(
                        "Shipment is missing valid required fields"
                    )

                try:
                    eta = date.fromisoformat(item["eta"])

                except ValueError as exc:
                    raise HTTPResponseError(
                        "Invalid shipment ETA date format"
                    ) from exc

                shipment = Shipment(
                    awb=item["awb"],
                    status=item["status"],
                    eta=eta
                )

                # Yield one shipment at a time
                yield shipment

            # Move to the next page
            page = next_page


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