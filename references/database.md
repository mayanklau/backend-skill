# Database Reference — SQL, NoSQL, ORM, Migrations

## Decision Tree
```
Structured relational data, ACID transactions → PostgreSQL (primary choice)
Document-oriented, flexible schema          → MongoDB
Time-series (metrics, logs, IoT)            → TimescaleDB or InfluxDB
Graph data (relationships, social, attack chains) → Neo4j
Full-text search                            → Elasticsearch or pg_trgm
Key-value / cache                           → Redis (see caching.md)
Embedded / testing                          → SQLite
```

## SQLAlchemy 2.x Async Setup (FastAPI + PostgreSQL)
```python
# src/database.py
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from .config import settings

engine = create_async_engine(
    settings.DATABASE_URL,  # postgresql+asyncpg://user:pass@host/db
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,
    echo=settings.DEBUG,
)

SessionLocal = async_sessionmaker(engine, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

# Dependency
async def get_db() -> AsyncSession:
    async with SessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
```

## Model Template
```python
# src/models/resource.py
from sqlalchemy import String, Boolean, DateTime, ForeignKey, Text, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from datetime import datetime, timezone
import uuid
from ..database import Base

class Resource(Base):
    __tablename__ = "resources"
    __table_args__ = (
        Index("ix_resources_user_id_status", "user_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(50), default="active")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    user: Mapped["User"] = relationship("User", back_populates="resources")
```

## Repository Pattern
```python
# src/repositories/resource_repo.py
from sqlalchemy import select, update, delete, func
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID
from ..models.resource import Resource
from ..schemas.resource import ResourceCreate, ResourceUpdate

class ResourceRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_id(self, resource_id: UUID) -> Resource | None:
        stmt = select(Resource).where(Resource.id == resource_id, Resource.is_deleted == False)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_user(
        self, user_id: UUID, page: int = 1, limit: int = 20, status: str | None = None
    ) -> tuple[list[Resource], int]:
        stmt = select(Resource).where(Resource.user_id == user_id, Resource.is_deleted == False)
        if status:
            stmt = stmt.where(Resource.status == status)
        
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await self.db.execute(count_stmt)).scalar()
        
        stmt = stmt.offset((page - 1) * limit).limit(limit).order_by(Resource.created_at.desc())
        result = await self.db.execute(stmt)
        return result.scalars().all(), total

    async def create(self, user_id: UUID, data: ResourceCreate) -> Resource:
        resource = Resource(user_id=user_id, **data.model_dump())
        self.db.add(resource)
        await self.db.flush()
        await self.db.refresh(resource)
        return resource

    async def update(self, resource_id: UUID, data: ResourceUpdate) -> Resource | None:
        stmt = (
            update(Resource)
            .where(Resource.id == resource_id)
            .values(**data.model_dump(exclude_unset=True))
            .returning(Resource)
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def soft_delete(self, resource_id: UUID) -> bool:
        stmt = update(Resource).where(Resource.id == resource_id).values(is_deleted=True)
        result = await self.db.execute(stmt)
        return result.rowcount > 0
```

## Alembic Migrations
```python
# alembic/env.py — key setup
from src.database import Base
from src import models  # noqa: import all models so Alembic sees them
target_metadata = Base.metadata

# Usage:
# alembic revision --autogenerate -m "add resources table"
# alembic upgrade head
# alembic downgrade -1
```

## MongoDB (Motor + Beanie)
```python
# src/database.py
from motor.motor_asyncio import AsyncIOMotorClient
from beanie import init_beanie
from .models.resource import Resource

async def init_db():
    client = AsyncIOMotorClient(settings.MONGO_URL)
    await init_beanie(database=client[settings.MONGO_DB], document_models=[Resource])

# src/models/resource.py
from beanie import Document
from pydantic import Field
from datetime import datetime, timezone
import uuid

class Resource(Document):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    name: str
    status: str = "active"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "resources"
        indexes = [
            [("user_id", 1), ("status", 1)],  # compound index
        ]
```

## Connection Pooling Best Practices
```
PostgreSQL: pool_size=10, max_overflow=20 per service instance
MongoDB: maxPoolSize=50 (Motor default)
Always: pool_pre_ping=True to detect stale connections
Never: open a new connection per request
```

## N+1 Query Prevention
```python
# BAD: N+1
resources = await repo.list()
for r in resources:
    user = await user_repo.get(r.user_id)  # N queries!

# GOOD: Eager loading with SQLAlchemy
stmt = select(Resource).options(selectinload(Resource.user))
```

## Database Transactions
```python
# Use for multi-step operations that must all succeed or fail together
async def transfer_ownership(from_id: UUID, to_id: UUID, resource_id: UUID, db: AsyncSession):
    async with db.begin_nested():  # savepoint
        resource = await resource_repo.get_by_id(resource_id)
        if resource.user_id != from_id:
            raise PermissionError("Not owner")
        await resource_repo.update(resource_id, ResourceUpdate(user_id=to_id))
        await audit_repo.log("ownership_transfer", resource_id, from_id, to_id)
        # Both happen or neither
```

## Soft Delete Pattern (use universally)
- Add `is_deleted: bool = False` and `deleted_at: datetime | None` to all entities
- All queries filter `WHERE is_deleted = FALSE`
- Expose a separate admin endpoint for hard purge
- Add a `deleted_resources` view for audit
