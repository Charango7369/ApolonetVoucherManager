from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.limiter import limiter
from app.routers import auth, mikrotik, reports, sales, tenants, users, vouchers
from app.services.seed import seed_initial_data


@asynccontextmanager
async def lifespan(_: FastAPI):
    db = SessionLocal()
    try:
        seed_initial_data(db)
    finally:
        db.close()
    yield


app = FastAPI(title=settings.APP_NAME, version="1.0.0-mvp", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.get_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(tenants.router)
app.include_router(mikrotik.router)
app.include_router(vouchers.router)
app.include_router(sales.router)
app.include_router(reports.router)
app.include_router(users.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "app": settings.APP_NAME, "mikrotik_mode": settings.MIKROTIK_MODE}
