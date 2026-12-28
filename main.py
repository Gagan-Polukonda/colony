from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse

import jobs

from reliable_redis.core.client import KVStore, RedisClient, RedisUnavailable, TokenBucket
from reliable_redis.queue import JobQueue


@asynccontextmanager
async def lifespan(app: FastAPI):
    with RedisClient(retries=1) as r:
        app.state.queue = JobQueue(r, name="jobs")
        app.state.owners = KVStore(r, prefix="job_owner")
        app.state.rate_bucket = TokenBucket(r, prefix="rate_bucket")
        yield

app = FastAPI(
    title="colony",
    description="The application layer of a distributed system, organized like an ant colony",
    lifespan=lifespan,
)

app.include_router(jobs.router)

def redis_unavailable(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"detail": "Service temporarily unavailable"},
        headers={"Retry-After": "5"},
    )


for error in RedisUnavailable:
    app.add_exception_handler(error, redis_unavailable)


@app.get("/", response_class=PlainTextResponse)
def root():
    return f"{app.title}\n\n{app.description}"

@app.get("/health")
def health():
    return {"status": "ok"}
