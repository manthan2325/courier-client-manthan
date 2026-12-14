import logging 
import requests

from requests.exceptions import(
    Timeout,
    ConnectionError,
    RequestException,
    JSONDecodeError
)

from .errors import(
    HTTPConnectionFailure,
    HTTPTimeoutError,
    HTTPResponseError,
    HTTPStatusError,
    HTTPClientError
)

from .config import settings

logging.basicConfig(
    level = logging.INFO,
    format = "%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger(__name__)

class HTTPClient:

    def __init__(self):

        self.base_url = settings.HTTPBIN_BASE_URL

        self.session = requests.Session()

        self.session.headers.update({
            "Accept": "application/json",
            "User-Agent": settings.CLIENT_NAME,
            "X-Client": settings.CLIENT_NAME
        })

        self.time_out = settings.HTTP_TIMEOUT


    def get(self,endpoint,headers=None):

        return self._request(
            method="GET",
            endpoint = endpoint,
            headers = headers
        )

    def post(self,endpoint,json=None,headers=None):

        return self._request(
            method="POST",
            json = json,
            endpoint = endpoint,
            headers = headers
        )

    def _request(
        self,
        method,
        endpoint,
        json = None,
        headers = None 
    ):
        url = f"{self.base_url}/{endpoint.lstrip('/')}"


        try:
            logger.info(
                "Sending %s request to the %s",
                method,
                url
            )
            response = self.session.request(
                method=method,
                url=url,
                json=json,
                headers=headers,
                timeout=self.time_out
            )

            logger.info(
                "Received HTTP status: %s",
                response.status_code
            )

            return response

        except Timeout as exc:

            logger.error("Request timed out")

            raise HTTPTimeoutError(
                "The server took too long to respond"
            ) from exc

        except ConnectionError as exc:

            logger.error("Connection failed")

            raise HTTPConnectionFailure(
                "Unable to connect to the server"
            ) from exc

        except RequestException as exc:

            logger.exception("HTTP request failed")

            raise HTTPClientError(
                "Unexpected HTTP client error"
            ) from exc

    @staticmethod
    def validate_status(response, expected_status):

        if response.status_code != expected_status:

            raise HTTPStatusError(
                response.status_code,
                f"Expected {expected_status}"
            )

    @staticmethod
    def parse_json(response):

        try:
            return response.json()

        except ValueError as exc:

            raise HTTPResponseError(
                "Server returned an invalid JSON response"
            ) from exc

    def close(self):

        self.session.close()

    def __enter__(self):

        return self

    def __exit__(self, exc_type, exc_value, traceback):

        self.close()
        



