# Testing Reference — Unit, Integration, E2E, Contract

## Test Pyramid
```
E2E Tests (few, slow, expensive)           — test full user flows via API
Integration Tests (moderate)               — test service + real DB/cache
Unit Tests (many, fast, isolated)          — test pure functions, services in isolation
```

## FastAPI Test Setup (pytest + httpx)
```python
# tests/conftest.py
import pytest, pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from src.main import app
from src.database import Base, get_db
from src.deps import get_current_user
from tests.factories import UserFactory

TEST_DB_URL = "postgresql+asyncpg://test:test@localhost:5432/test_db"

@pytest_asyncio.fixture(scope="session")
async def engine():
    engine = create_async_engine(TEST_DB_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()

@pytest_asyncio.fixture
async def db(engine):
    async_session = async_sessionmaker(engine, expire_on_commit=False)
    async with async_session() as session:
        yield session
        await session.rollback()

@pytest_asyncio.fixture
async def client(db):
    # Override DB dependency
    async def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()

@pytest_asyncio.fixture
async def auth_client(client, db):
    user = await UserFactory.create(db)
    # Override auth dependency
    app.dependency_overrides[get_current_user] = lambda: user
    yield client, user
    app.dependency_overrides.pop(get_current_user, None)
```

## Unit Test Pattern (service layer)
```python
# tests/unit/test_resource_service.py
import pytest
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4
from src.services.resource_service import ResourceService
from src.schemas.resource import ResourceCreate

@pytest.fixture
def mock_repo():
    return AsyncMock()

@pytest.fixture
def service(mock_repo):
    return ResourceService(repo=mock_repo)

@pytest.mark.asyncio
async def test_create_resource_success(service, mock_repo):
    user_id = uuid4()
    data = ResourceCreate(name="Test Resource", description="Desc")
    mock_repo.create.return_value = MagicMock(id=uuid4(), name="Test Resource", user_id=user_id)
    
    result = await service.create(user_id=user_id, data=data)
    
    mock_repo.create.assert_awaited_once_with(user_id=user_id, data=data)
    assert result.name == "Test Resource"

@pytest.mark.asyncio
async def test_create_resource_duplicate_name_raises(service, mock_repo):
    from src.exceptions import ConflictError
    mock_repo.get_by_name.return_value = MagicMock()  # Exists
    
    with pytest.raises(ConflictError, match="Resource with this name already exists"):
        await service.create(user_id=uuid4(), data=ResourceCreate(name="Existing"))
```

## Integration Test Pattern (API layer)
```python
# tests/integration/test_resource_api.py
import pytest

@pytest.mark.asyncio
async def test_create_resource(auth_client):
    client, user = auth_client
    response = await client.post("/api/v1/resources", json={"name": "My Resource"})
    
    assert response.status_code == 201
    body = response.json()
    assert body["data"]["name"] == "My Resource"
    assert "id" in body["data"]

@pytest.mark.asyncio
async def test_get_resource_not_found(auth_client):
    client, _ = auth_client
    from uuid import uuid4
    response = await client.get(f"/api/v1/resources/{uuid4()}")
    assert response.status_code == 404

@pytest.mark.asyncio
async def test_list_resources_pagination(auth_client):
    client, user = auth_client
    # Create 5 resources
    for i in range(5):
        await client.post("/api/v1/resources", json={"name": f"Resource {i}"})
    
    response = await client.get("/api/v1/resources?page=1&limit=2")
    body = response.json()
    assert len(body["data"]) == 2
    assert body["meta"]["total"] >= 5
```

## Factory Pattern (test data generation)
```python
# tests/factories.py
import factory
from factory.alchemy import SQLAlchemyModelFactory
from src.models.user import User
from src.models.resource import Resource
from src.auth.jwt import hash_password

class UserFactory(SQLAlchemyModelFactory):
    class Meta:
        model = User
        sqlalchemy_session_persistence = "commit"
    
    id = factory.LazyFunction(uuid4)
    email = factory.Sequence(lambda n: f"user{n}@example.com")
    name = factory.Faker("name")
    password_hash = factory.LazyFunction(lambda: hash_password("TestPassword123!"))
    is_active = True
    roles = ["user"]

class ResourceFactory(SQLAlchemyModelFactory):
    class Meta:
        model = Resource
    
    id = factory.LazyFunction(uuid4)
    name = factory.Faker("word")
    user = factory.SubFactory(UserFactory)
```

## E2E Test Pattern (full stack)
```python
# tests/e2e/test_auth_flow.py
@pytest.mark.asyncio
async def test_full_auth_flow(client):
    # Register
    reg = await client.post("/api/v1/auth/register", json={
        "email": "test@example.com", "password": "TestPass123!", "name": "Test User"
    })
    assert reg.status_code == 201

    # Login
    login = await client.post("/api/v1/auth/login", json={
        "email": "test@example.com", "password": "TestPass123!"
    })
    assert login.status_code == 200
    tokens = login.json()
    assert "access_token" in tokens

    # Use access token
    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me.status_code == 200
    assert me.json()["data"]["email"] == "test@example.com"

    # Refresh token
    refresh = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refresh.status_code == 200
    assert "access_token" in refresh.json()
```

## Express / Node.js Testing (Vitest + Supertest)
```typescript
// tests/integration/resources.test.ts
import { describe, it, expect, beforeAll, afterAll } from 'vitest';
import request from 'supertest';
import { app } from '../../src/app';
import { db } from '../../src/database';

describe('Resource API', () => {
  let authToken: string;

  beforeAll(async () => {
    // Login and get token
    const res = await request(app).post('/api/v1/auth/login')
      .send({ email: 'test@example.com', password: 'TestPass123!' });
    authToken = res.body.access_token;
  });

  it('creates a resource', async () => {
    const res = await request(app)
      .post('/api/v1/resources')
      .set('Authorization', `Bearer ${authToken}`)
      .send({ name: 'Test Resource' });
    expect(res.status).toBe(201);
    expect(res.body.data.name).toBe('Test Resource');
  });
});
```

## Test Coverage Requirements
```toml
# pytest.ini / pyproject.toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]

[tool.coverage.run]
source = ["src"]
omit = ["*/migrations/*", "*/conftest.py"]

[tool.coverage.report]
fail_under = 80  # Minimum 80% coverage
```

## Makefile Test Commands
```makefile
test:
	pytest tests/ -v --cov=src --cov-report=term-missing

test-unit:
	pytest tests/unit/ -v

test-integration:
	pytest tests/integration/ -v --db-url=$(TEST_DATABASE_URL)

test-e2e:
	pytest tests/e2e/ -v

lint:
	ruff check src/ tests/
	mypy src/
```
