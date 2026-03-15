# Microservices & Service Mesh Reference

## Service Decomposition Principles
```
Split by business domain (DDD bounded contexts), NOT by technical layer
Each service: owns its own DB, deploys independently, communicates via API or events
Good size: one team can own it, one sprint to rewrite it
```

## Service Communication Patterns

### Sync (REST / gRPC) — use for:
- User-facing requests requiring immediate response
- Query operations with strict consistency needs
- Simple request-reply with low latency

### Async (Kafka / RabbitMQ) — use for:
- Cross-service state changes
- Long-running processes
- Decoupled event notification

## Service Registry & Discovery
```python
# Health-check driven service discovery via Docker/K8s DNS
# Service A calls Service B: http://service-b:8000/api/v1/...
# In Kubernetes: http://service-b.namespace.svc.cluster.local

# HTTP client with retry + circuit breaker (Python)
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

class ServiceClient:
    def __init__(self, base_url: str, timeout: int = 10):
        self.client = httpx.AsyncClient(
            base_url=base_url,
            timeout=timeout,
            headers={"X-Service-Name": "my-service"},
        )

    @retry(
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.ConnectError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
    )
    async def get(self, path: str, **kwargs) -> dict:
        resp = await self.client.get(path, **kwargs)
        resp.raise_for_status()
        return resp.json()
```

## Circuit Breaker Pattern
```python
# src/utils/circuit_breaker.py
from enum import Enum
import asyncio, time

class CircuitState(Enum):
    CLOSED = "closed"      # Normal
    OPEN = "open"          # Failing, reject fast
    HALF_OPEN = "half_open"  # Testing recovery

class CircuitBreaker:
    def __init__(self, failure_threshold=5, timeout=60):
        self.failure_threshold = failure_threshold
        self.timeout = timeout
        self.failures = 0
        self.state = CircuitState.CLOSED
        self.last_failure_time = 0

    async def call(self, func, *args, **kwargs):
        if self.state == CircuitState.OPEN:
            if time.time() - self.last_failure_time > self.timeout:
                self.state = CircuitState.HALF_OPEN
            else:
                raise RuntimeError("Circuit breaker OPEN — service unavailable")

        try:
            result = await func(*args, **kwargs)
            self._on_success()
            return result
        except Exception as e:
            self._on_failure()
            raise

    def _on_success(self):
        self.failures = 0
        self.state = CircuitState.CLOSED

    def _on_failure(self):
        self.failures += 1
        self.last_failure_time = time.time()
        if self.failures >= self.failure_threshold:
            self.state = CircuitState.OPEN
```

## API Gateway Pattern
```nginx
# nginx.conf — simple API gateway
upstream auth_service    { server auth-service:8000; }
upstream resource_service { server resource-service:8001; }

server {
    listen 80;
    
    location /api/v1/auth/     { proxy_pass http://auth_service; }
    location /api/v1/resources/ { proxy_pass http://resource_service; }
    
    # Rate limiting
    limit_req_zone $binary_remote_addr zone=api:10m rate=100r/m;
    limit_req zone=api burst=20 nodelay;
}
```

## Service-to-Service Auth (JWT Service Account)
```python
# Each service has its own service account JWT for internal calls
def create_service_token(service_name: str) -> str:
    return jwt.encode(
        {"sub": service_name, "type": "service", "exp": datetime.utcnow() + timedelta(hours=1)},
        settings.SERVICE_JWT_SECRET,
        algorithm="HS256",
    )

# Middleware to accept service tokens on internal endpoints
async def get_service_caller(credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme)):
    try:
        payload = jwt.decode(credentials.credentials, settings.SERVICE_JWT_SECRET, algorithms=["HS256"])
        if payload.get("type") != "service":
            raise HTTPException(403, "Not a service token")
        return payload["sub"]
    except JWTError:
        raise HTTPException(401, "Invalid service token")
```

## Saga Pattern (distributed transactions)
```python
# Choreography-based saga using events
# Each service listens for events and publishes its own

# Order Service:
# 1. Create order (PENDING) → publish order.created
# Payment Service:
# 2. Hear order.created → charge card → publish payment.completed | payment.failed
# Inventory Service:
# 3. Hear payment.completed → reserve stock → publish inventory.reserved | inventory.failed
# Order Service:
# 4. Hear inventory.reserved → update order to CONFIRMED
# 4. Hear payment.failed | inventory.failed → publish order.cancelled, trigger compensations

class SagaStep:
    async def execute(self, context: dict) -> dict: ...
    async def compensate(self, context: dict) -> None: ...  # Rollback
```

## Monorepo Structure (multiple services)
```
repo/
├── services/
│   ├── auth-service/
│   │   ├── src/
│   │   ├── tests/
│   │   ├── Dockerfile
│   │   └── pyproject.toml
│   ├── resource-service/
│   └── notification-service/
├── packages/              # Shared libraries
│   ├── common-schemas/    # Shared Pydantic models
│   └── event-schemas/     # Shared Kafka event schemas
├── infra/
│   ├── docker-compose.yml
│   └── k8s/
├── Makefile               # Top-level commands
└── README.md
```
