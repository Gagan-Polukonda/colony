from fastapi import Depends, HTTPException, Request, Response

from auth import verify_api_key
from config import settings


def rate_limit(request: Request, response: Response, user: str = Depends(verify_api_key)) -> None:
    limit = settings.rate_limit_requests
    allowed, left, wait = request.app.state.rate_bucket.take(
        user, capacity=limit, period=settings.rate_limit_window_seconds
    )

    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(wait)},
            )

    response.headers["X-RateLimit-Limit"] = str(limit)
    response.headers["X-RateLimit-Remaining"] = str(left)