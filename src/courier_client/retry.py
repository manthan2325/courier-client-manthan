import random
import time


class RetryPolicy:

    RETRYABLE_STATUS_CODES = {
        429,
        502,
        503,
        504
    }
    def __init__(self,max_attempts=3,base_delay=0.5,max_jitter = 0.2,sleep=time.sleep,random_func=random.uniform):

        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")

        if base_delay < 0:
            raise ValueError("base_delay cannot be negative")

        if max_jitter < 0:
            raise ValueError("max_jitter cannot be negative")

        self.max_attempts = max_attempts
        self.base_delay = base_delay
        self.max_jitter = max_jitter
        self.sleep = sleep
        self.random_func = random_func

    def should_retry(self,attempt,method,headers=None,status_code=None,exception=None):

        if attempt >= self.max_attempts:
            return False

        method = method.upper()

        if method in ('GET','PUT','DELETE'):
            safe_method = True
        elif method == "POST":
            headers = headers or {}

            safe_method = any(
                key.lower() == "idempotency-key" and bool(value)
                for key,value in headers.items()
            )
        else:
            safe_method = False

        if not safe_method:
            return False

        if exception is not None:
            import requests

            return isinstance(
                exception,
                (
                    requests.exceptions.Timeout,
                    requests.exceptions.ConnectionError
                )
            )

        # Retry only the specified HTTP status codes
        return status_code in self.RETRYABLE_STATUS_CODES

    def calculate_delay(self,retry_number):

        if retry_number < 1:
            raise ValueError("retry number must be atleast 1")

        base_delay = self.base_delay * (2 ** (retry_number - 1))

        jitter = self.random_func(0,self.max_jitter)

        return base_delay * (1 + jitter)

    def get_delay(self,retry_number,retry_after = None):

        if retry_after is not None:
            try:
                retry_after = float(retry_after)

                if retry_after >= 0:
                    return retry_after
            except (TypeError,ValueError):
                pass

        return self.calculate_delay(retry_number)

    def wait(self,retry_number,retry_after=None):

        delay = self.get_delay(
            retry_number,
            retry_after
        )
        self.sleep(delay)

        return delay




