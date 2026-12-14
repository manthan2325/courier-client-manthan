
from courier_client.client import FastShipClient



def test_client_configures_headers_and_masks_token():
    client = FastShipClient(
        base_url="https://api.fastship.com",
        token="test-token",
    )
    try:
        assert client.session.headers["User-Agent"] == FastShipClient.USER_AGENT
        assert client.session.headers["Authorization"] == "Bearer test-token"
        assert client.authorization_display == "Bearer ********"
    finally:
        client.close()

