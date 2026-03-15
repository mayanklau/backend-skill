# FastAPI Boilerplate — Copy and adapt per project

## pyproject.toml
```toml
[tool.poetry]
name = "myapp"
version = "0.1.0"
description = ""
python = "^3.12"

[tool.poetry.dependencies]
fastapi = "^0.115"
uvicorn = {extras = ["standard"], version = "^0.32"}
sqlalchemy = {extras = ["asyncio"], version = "^2.0"}
asyncpg = "^0.30"
alembic = "^1.14"
redis = {extras = ["hiredis"], version = "^5.2"}
pydantic = {extras = ["email"], version = "^2.10"}
pydantic-settings = "^2.7"
python-jose = {extras = ["cryptography"], version = "^3.3"}
passlib = {extras = ["bcrypt"], version = "^1.7"}
httpx = "^0.28"
tenacity = "^9.0"
structlog = "^24.4"

[tool.poetry.group.dev.dependencies]
pytest = "^8.3"
pytest-asyncio = "^0.24"
pytest-cov = "^6.0"
httpx = "^0.28"
ruff = "^0.8"
mypy = "^1.13"
factory-boy = "^3.3"

[tool.ruff]
line-length = 100
select = ["E", "F", "I", "N", "UP"]

[tool.mypy]
python_version = "3.12"
strict = true

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
```

## requirements.txt (if not using Poetry)
```
fastapi>=0.115.0
uvicorn[standard]>=0.32.0
sqlalchemy[asyncio]>=2.0.0
asyncpg>=0.30.0
alembic>=1.14.0
redis[hiredis]>=5.2.0
pydantic[email]>=2.10.0
pydantic-settings>=2.7.0
python-jose[cryptography]>=3.3.0
passlib[bcrypt]>=1.7.4
httpx>=0.28.0
tenacity>=9.0.0
aiokafka>=0.11.0
celery[redis]>=5.4.0
slowapi>=0.1.9
python-multipart>=0.0.19
```

## requirements-dev.txt
```
pytest>=8.3.0
pytest-asyncio>=0.24.0
pytest-cov>=6.0.0
ruff>=0.8.0
mypy>=1.13.0
factory-boy>=3.3.0
```

## src/config.py
```python
from pydantic_settings import BaseSettings
from pydantic import field_validator
from typing import ClassVar

class Settings(BaseSettings):
    # App
    APP_NAME: str = "MyApp"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    WORKERS: int = 4

    # Database
    DATABASE_URL: str
    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # Auth
    JWT_SECRET: str
    JWT_REFRESH_SECRET: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # CORS
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]

    # Optional: Kafka
    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"

    # Optional: Sentry
    SENTRY_DSN: str | None = None

    model_config = {"env_file": ".env", "case_sensitive": True}

settings = Settings()
```

## src/main.py
```python
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .config import settings
from .database import engine, Base
from .middleware.request_id import RequestIDMiddleware
from .middleware.logging import RequestLoggingMiddleware
from .api.v1 import router as v1_router
from .api.health import router as health_router
import logging

logging.basicConfig(level=settings.LOG_LEVEL)
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    # Init resources
    yield
    # Cleanup
    await engine.dispose()
    logger.info("Shutdown complete")

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
    docs_url="/api/docs" if settings.DEBUG else None,
    redoc_url="/api/redoc" if settings.DEBUG else None,
)

app.add_middleware(RequestIDMiddleware)
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(v1_router, prefix="/api/v1")
```

## .env.example
```
APP_NAME=MyApp
APP_VERSION=0.1.0
ENVIRONMENT=development
DEBUG=true
LOG_LEVEL=INFO

DATABASE_URL=postgresql+asyncpg://app:password@localhost:5432/appdb
REDIS_URL=redis://localhost:6379/0
KAFKA_BOOTSTRAP_SERVERS=localhost:9092

JWT_SECRET=changeme-generate-with-openssl-rand-hex-32
JWT_REFRESH_SECRET=changeme-generate-with-openssl-rand-hex-32

CORS_ORIGINS=["http://localhost:3000"]

SENTRY_DSN=
```
