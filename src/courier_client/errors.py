class HTTPClientError(Exception):
    """Base exception for HTTP client errors."""


class HTTPConnectionFailure(HTTPClientError):
    """Raised when the server cannot be reached."""


class HTTPTimeoutError(HTTPClientError):
    """Raised when a request exceeds its timeout."""


class HTTPResponseError(HTTPClientError):
    """Raised when the response is invalid or unexpected."""


class HTTPStatusError(HTTPClientError):
    """Raised when an unexpected HTTP status is received."""

    def __init__(self, status_code, message):
        self.status_code = status_code
        super().__init__(
            f"HTTP {status_code}: {message}"
        )




class CourierError(Exception):
    """Base Exception for all the courier errors"""

    
class FastShipError(CourierError):
    """Base exception for all FastShip SDK errors."""


class ConfigurationError(FastShipError):
    """Raised when client configuration is invalid."""

class HTTPStatusError(HTTPResponseError):
    """Raised when the server returns an unexpected status code."""

    def __init__(self, status_code, message):
        self.status_code = status_code

        super().__init__(
            f"HTTP {status_code}: {message}"
        )

class ConfigurationError(FastShipError):
    """Raised when client configuration is invalid."""


class HTTPClientError(FastShipError):
    """Base exception for HTTP communication errors."""


class HTTPTimeoutError(HTTPClientError):
    """Raised when the request times out."""


class HTTPConnectionFailure(HTTPClientError):
    """Raised when connection to the server fails."""

class ShipmentNotFound(HTTPClientError):

    def __init__(self, awb):
        self.awb = awb
        super().__init__(f"AWB {awb} not found")

class CancellationNotAllowed(FastShipError):

    def __init__(self,message = "Shipment already picked up"):
        super().__init__(message)






################################################################# M6- Status Codes Error


class BadRequest(HTTPClientError):
    """Raised when the server returns HTTP 400."""


class AuthenticationError(HTTPClientError):
    """Raised when authentication or authorization fails."""


class ConflictError(HTTPClientError):
    """Raised when the requested operation conflicts with resource state."""


class ValidationFailed(HTTPClientError):
    """Raised when server-side validation fails."""

    def __init__(self, field_errors):
        self.field_errors = field_errors

        messages = []

        for field, errors in field_errors.items():
            if isinstance(errors, list):
                for error in errors:
                    messages.append(f"{field}: {error}")
            else:
                messages.append(f"{field}: {errors}")

        message = "; ".join(messages) or "Validation failed"
        super().__init__(message)


class RateLimited(HTTPClientError):
    """Raised when the server rate-limits the request."""

    def __init__(self, retry_after):
        self.retry_after = retry_after
        super().__init__(
            f"slow down, retry after {retry_after}s"
        )

class ServerError(HTTPClientError):
    """Raised when the server returns a 5xx response."""


class UpstreamTimeout(HTTPClientError):
    """Raised when the upstream request times out."""


class UpstreamUnavailable(HTTPClientError):
    """Raised when the upstream server cannot be reached."""


class CancellationNotAllowed(ConflictError):
    """Raised when a shipment cannot be cancelled."""
