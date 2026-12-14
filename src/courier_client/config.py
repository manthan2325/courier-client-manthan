
import os
from dotenv import load_dotenv

load_dotenv()


class Settings:

    HTTPBIN_BASE_URL = os.getenv(
        "HTTPBIN_BASE_URL",
        "https://httpbin.org"
    ).rstrip("/")

    HTTP_TIMEOUT = float(
        os.getenv("HTTP_TIMEOUT","5")
    )

    CLIENT_NAME = os.getenv(
        "CLIENT_NAME",
        "courier-sdk/0.1"
    )

settings = Settings()

