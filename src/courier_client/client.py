
import os
import requests
from dotenv import load_dotenv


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
        return self.session.request(
            method=method,
            url=url,
            **kwargs
        )

    def get(self, endpoint, **kwargs):
        return self.request("GET", endpoint, **kwargs)

    def post(self, endpoint, **kwargs):
        return self.request("POST", endpoint, **kwargs)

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
