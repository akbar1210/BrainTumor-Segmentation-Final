
from app.middleware.security import InMemoryRateLimiter


def test_rate_limiter_allows_requests_under_limit():
    limiter = InMemoryRateLimiter()

    assert limiter.is_allowed(
        key="127.0.0.1:/api/auth/login",
        limit=3,
    )

    assert limiter.is_allowed(
        key="127.0.0.1:/api/auth/login",
        limit=3,
    )


def test_rate_limiter_blocks_requests_over_limit():
    limiter = InMemoryRateLimiter()

    for _ in range(3):
        assert limiter.is_allowed(
            key="127.0.0.1:/api/auth/login",
            limit=3,
        )

    assert not limiter.is_allowed(
        key="127.0.0.1:/api/auth/login",
        limit=3,
    )


def test_rate_limit_is_separated_by_key():
    limiter = InMemoryRateLimiter()

    for _ in range(2):
        limiter.is_allowed(
            key="127.0.0.1:/api/auth/login",
            limit=2,
        )

    assert limiter.is_allowed(
        key="127.0.0.1:/api/auth/register",
        limit=2,
    )
