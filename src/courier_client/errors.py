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


class FastShipError(Exception):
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

class ShipmentNotFound(FastShipError):

    def __init__(self, awb):
        self.awb = awb
        super().__init__(f"AWB {awb} not found")

class CancellationNotAllowed(FastShipError):

    def __init__(self,message = "Shipment already picked up"):
        super().__init__(message)