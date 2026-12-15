
import pytest
import requests

from courier_client.retry import RetryPolicy


@pytest.fixture
def delays():
    return []


@pytest.fixture
def policy(delays):
    return RetryPolicy(
        sleep=lambda seconds: delays.append(seconds),
        random_func=lambda minimum, maximum: 0
    )


# 1. Test exponential backoff

def test_calculate_first_delay(policy):
    assert policy.calculate_delay(1) == 0.5


def test_calculate_second_delay(policy):
    assert policy.calculate_delay(2) == 1.0


# 2. Test jitter

def test_calculate_delay_with_jitter():
    policy = RetryPolicy(
        random_func=lambda minimum, maximum: 0.2
    )

    assert policy.calculate_delay(1) == 0.6


# 3. Test sleep injection

def test_wait_uses_injected_sleep(policy, delays):
    policy.wait(1)

    assert delays == [0.5]


# 4. Test Retry-After

def test_retry_after_takes_priority(policy):
    assert policy.get_delay(1, retry_after="5") == 5.0


def test_invalid_retry_after_uses_backoff(policy):
    assert policy.get_delay(1, retry_after="invalid") == 0.5


# 5. Test retryable HTTP status codes

@pytest.mark.parametrize(
    "status_code",
    [429, 502, 503, 504]
)
def test_retryable_status_codes(policy, status_code):
    assert policy.should_retry(
        attempt=1,
        method="GET",
        status_code=status_code
    ) is True


@pytest.mark.parametrize(
    "status_code",
    [400, 401, 403, 404, 409, 422, 500]
)
def test_non_retryable_status_codes(policy, status_code):
    assert policy.should_retry(
        attempt=1,
        method="GET",
        status_code=status_code
    ) is False


# 6. Test retryable network exceptions

def test_timeout_is_retryable(policy):
    assert policy.should_retry(
        attempt=1,
        method="GET",
        exception=requests.exceptions.Timeout()
    ) is True


def test_connection_error_is_retryable(policy):
    assert policy.should_retry(
        attempt=1,
        method="GET",
        exception=requests.exceptions.ConnectionError()
    ) is True


def test_other_exception_is_not_retryable(policy):
    assert policy.should_retry(
        attempt=1,
        method="GET",
        exception=ValueError()
    ) is False


# 7. Test safe HTTP methods

@pytest.mark.parametrize(
    "method",
    ["GET", "PUT", "DELETE"]
)
def test_safe_methods_can_retry(policy, method):
    assert policy.should_retry(
        attempt=1,
        method=method,
        status_code=503
    ) is True


# 8. Test POST idempotency

def test_post_with_idempotency_key_can_retry(policy):
    assert policy.should_retry(
        attempt=1,
        method="POST",
        headers={"Idempotency-Key": "ORDER123"},
        status_code=503
    ) is True


def test_post_without_idempotency_key_cannot_retry(policy):
    assert policy.should_retry(
        attempt=1,
        method="POST",
        headers={},
        status_code=503
    ) is False


def test_post_with_empty_idempotency_key_cannot_retry(policy):
    assert policy.should_retry(
        attempt=1,
        method="POST",
        headers={"Idempotency-Key": ""},
        status_code=503
    ) is False


# 9. Test maximum attempts

def test_maximum_attempts_reached(policy):
    assert policy.should_retry(
        attempt=3,
        method="GET",
        status_code=503
    ) is False


def test_retry_allowed_before_maximum_attempts(policy):
    assert policy.should_retry(
        attempt=2,
        method="GET",
        status_code=503
    ) is True


# 10. Test invalid delay input

def test_invalid_retry_number_raises_error(policy):
    with pytest.raises(ValueError):
        policy.calculate_delay(0)
