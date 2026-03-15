# 🛠️ Backend Engineering Skill

> A production-grade Claude skill for generating secure, tested, and deploy-ready backend code across all major frameworks, scenarios, and infrastructure stacks.

---

## 📦 What's Inside

```
backend-skill/
├── SKILL.md                          ← Master skill file (triggers + universal standards)
├── references/
│   ├── rest-api.md                   ← REST design, pagination, versioning, middleware stack
│   ├── auth.md                       ← JWT, OAuth2, RBAC, API keys, refresh token rotation
│   ├── database.md                   ← SQLAlchemy 2.x async, MongoDB, repository pattern, migrations
│   ├── caching.md                    ← Redis setup, cache-aside, stampede prevention, sessions
│   ├── messaging.md                  ← Kafka, Celery, BullMQ, RabbitMQ, outbox pattern
│   ├── agentic.md                    ← Agent loops, multi-agent pipelines, Bead Memory, HITL, SSE
│   ├── security.md                   ← OWASP Top 10, input validation, secrets management
│   ├── testing.md                    ← pytest, factories, unit/integration/e2e patterns
│   ├── deployment.md                 ← Multi-stage Docker, Compose, Kubernetes, GitHub Actions CI/CD
│   ├── observability.md              ← Structured JSON logging, OpenTelemetry, Prometheus, health checks
│   ├── microservices.md              ← Circuit breaker, saga, service-to-service auth, API gateway
│   ├── realtime.md                   ← WebSocket manager, SSE streaming, heartbeat
│   └── workers.md                    ← Celery beat, APScheduler, Redis Streams
├── assets/templates/
│   └── fastapi-boilerplate.md        ← Ready-to-use pyproject.toml, config, main.py, .env.example
└── scripts/
    └── package_skill.py              ← Skill packaging utility
```

---

## 🚀 Quick Start

### Installation (Claude Code)

```bash
# Option 1: Install .skill file directly
claude skill install backend.skill

# Option 2: Place folder manually (Claude.ai / Cowork)
cp -r backend-skill/ ~/.claude/skills/
```

### Trigger Phrases

Claude will automatically load this skill when you say things like:

| What you say | What loads |
|---|---|
| "Build me a FastAPI backend with JWT auth" | SKILL.md + rest-api.md + auth.md |
| "Add Redis caching to my service" | caching.md |
| "Set up Kafka event streaming" | messaging.md |
| "Build an agentic pipeline with tool use" | agentic.md |
| "Write tests for this API" | testing.md |
| "Dockerize this and set up CI/CD" | deployment.md |
| "Add structured logging and health checks" | observability.md |
| "Build a WebSocket chat server" | realtime.md |
| "Set up Celery background workers" | workers.md |
| "Give me a git-ready zip" | All references → full scaffold |

---

## 🗂️ Reference Guide

### `rest-api.md` — REST API Design
- URL conventions (`/resources`, `/resources/{id}/actions`)
- Standard response envelope with `data` + `meta`
- HTTP status code table
- Cursor-based and offset pagination
- Filtering, sorting, API versioning
- Full FastAPI and Express router templates
- Rate limiting with slowapi
- OpenAPI/Swagger configuration

### `auth.md` — Authentication & Authorization
- Auth model decision tree (JWT / OAuth2 / API keys / mTLS)
- JWT access + refresh token implementation
- FastAPI `get_current_user` dependency injection
- OAuth2/OIDC (Google SSO) with Authlib
- RBAC (role-based access control) with permission matrix
- API key generation, hashing, and validation
- Refresh token rotation with family-based revocation
- Security headers middleware
- Password policy and account lockout

### `database.md` — Databases & ORM
- Database selection decision tree
- SQLAlchemy 2.x async engine + session setup
- Declarative model template with indexes and soft delete
- Repository pattern (CRUD, pagination, soft delete)
- Alembic migration setup and commands
- MongoDB with Motor + Beanie
- Connection pooling best practices
- N+1 query prevention with eager loading
- Distributed transactions and savepoints

### `caching.md` — Caching & Sessions
- Cache TTL strategy
- Redis client setup with connection pool
- `@cached` decorator for service functions
- Cache key naming conventions
- Write-through and cache-aside patterns
- Redis distributed lock for concurrency control
- Server-side session storage
- In-memory TTL cache (single-process)
- Cache stampede prevention

### `messaging.md` — Message Queues & Events
- Queue selection decision tree
- Kafka producer (aiokafka) with idempotence + compression
- Kafka consumer with manual commit + DLQ handling
- Versioned event schema (BaseEvent pattern)
- Topic naming convention (`{domain}.{entity}.{event}`)
- Celery full setup: queues, retries, time limits
- BullMQ (Node.js/TypeScript) with exponential backoff
- RabbitMQ with aio-pika
- Dead letter queue (DLQ) pattern
- Outbox pattern for dual-write prevention

### `agentic.md` — AI / Agentic Pipelines
- ReAct agent loop with tool execution
- Multi-agent orchestration with topological ordering
- Tool definition pattern (BaseTool + schema)
- Bead Memory architecture (working → episodic → semantic → long-term)
- SSE streaming for agent responses
- HITL (Human-in-the-Loop) approval workflow with timeout
- LLM client abstraction (OpenAI + Anthropic + swappable)
- Agentic REST endpoint patterns

### `security.md` — Security Hardening
- OWASP Top 10 mitigations with code examples
- SQL injection prevention (parameterized queries)
- File upload validation (magic bytes, not extension)
- CORS strict configuration
- Request ID correlation middleware
- Secrets management (env → AWS Secrets Manager)
- Per-IP + per-user rate limiting
- Security headers (CSP, HSTS, X-Frame-Options)
- `.gitignore` security essentials
- Dependency vulnerability scanning

### `testing.md` — Testing
- Test pyramid (unit / integration / e2e)
- pytest + httpx async test setup
- DB fixture with per-test rollback
- Auth override fixture (`auth_client`)
- Unit test pattern (mocked repositories)
- Integration test pattern (real DB, API layer)
- Factory pattern with factory-boy
- E2E auth flow test
- Express/Vitest + Supertest equivalent
- Coverage configuration (80% minimum)
- Makefile test commands

### `deployment.md` — Docker & CI/CD
- Multi-stage Dockerfile (Python + Node.js)
- Non-root user security
- `docker-compose.yml` with PostgreSQL, Redis, Kafka, pgAdmin
- Health checks for all services
- Makefile with `dev`, `test`, `lint`, `migrate`, `docker-up`
- GitHub Actions CI workflow (test → lint → build → push)
- `.dockerignore` for lean images
- Kubernetes deployment with liveness + readiness probes

### `observability.md` — Observability
- JSON structured logging with custom formatter
- Request/response logging middleware with duration
- OpenTelemetry tracing (auto-instrument FastAPI, SQLAlchemy, Redis)
- Prometheus metrics (request count, latency histogram, custom counters)
- `/health`, `/health/ready`, `/health/live` endpoints
- Sentry error tracking integration
- Grafana alert rules (error rate, P95 latency, DB down)

### `microservices.md` — Microservices
- Service decomposition principles (DDD bounded contexts)
- Sync vs async communication decision tree
- HTTP client with retry + circuit breaker (tenacity)
- Circuit breaker state machine (CLOSED → OPEN → HALF_OPEN)
- Nginx API gateway config
- Service-to-service JWT auth
- Saga pattern (choreography-based)
- Monorepo structure

### `realtime.md` — WebSockets & SSE
- Room-based WebSocket connection manager
- Token-authenticated WebSocket handshake
- Broadcast with dead connection cleanup
- SSE job progress streaming with terminal events
- Node.js WebSocket server (ws library)
- Typed message protocol (discriminated unions)
- Heartbeat / keepalive pattern

### `workers.md` — Background Workers
- FastAPI `BackgroundTasks` (lightweight, same process)
- Celery task with soft/hard time limits + retry
- Celery Beat cron schedule
- Job status tracking (DB model + polling endpoint)
- APScheduler (in-process, no Redis needed)
- Redis Streams as lightweight queue alternative

---

## 🔧 Supported Stack

| Layer | Options |
|---|---|
| **Language** | Python 3.12+, TypeScript/Node.js 20, Go 1.22 |
| **Framework** | FastAPI, Express, NestJS, Django, Flask, Gin |
| **Database** | PostgreSQL, MongoDB, SQLite, TimescaleDB, Neo4j |
| **ORM** | SQLAlchemy 2.x, Prisma, GORM, Mongoose/Beanie |
| **Cache** | Redis, in-memory (cachetools) |
| **Queue** | Kafka (aiokafka), Celery, BullMQ, RabbitMQ, Redis Streams |
| **Auth** | JWT, OAuth2/OIDC, API keys, mTLS |
| **Testing** | pytest, Vitest, factory-boy, httpx |
| **Container** | Docker (multi-stage), Docker Compose, Kubernetes |
| **CI/CD** | GitHub Actions, GitLab CI |
| **Observability** | OpenTelemetry, Prometheus, Grafana, Sentry |

---

## 📐 Universal Code Standards

Every backend generated by this skill follows these non-negotiable rules:

1. **Layered architecture** — Routes → Services → Repositories → DB (no cross-layer leaking)
2. **Dependency injection** — All dependencies are injected, not instantiated inline
3. **Repository pattern** — All DB queries live in repositories, never in services or routes
4. **Fail fast** — Input validation at the API boundary (Pydantic / Zod / class-validator)
5. **Explicit error types** — Domain errors mapped to HTTP errors, never raw exceptions
6. **12-factor app** — Config from env, stateless processes, disposable containers
7. **Structured JSON logging** — Every request logged with correlation ID, duration, status
8. **No secrets in code** — `.env` only, `.env.example` committed, `.env` gitignored
9. **Type annotations** — Full type hints in Python, strict TypeScript
10. **Soft delete** — `is_deleted` + `deleted_at` on all entities, hard purge is admin-only

---

## 📋 Output Checklist

Every generated backend includes:

- [ ] `README.md` — prerequisites, setup, env vars table, test command
- [ ] `.env.example` — all variables with comments, no secrets
- [ ] `Makefile` — `make dev`, `make test`, `make lint`, `make migrate`, `make docker`
- [ ] `Dockerfile` — multi-stage, non-root user, health check
- [ ] `docker-compose.yml` — full stack with DB, Redis, and all dependencies
- [ ] `tests/` — at least unit + integration test files
- [ ] Structured JSON logging on every request
- [ ] `GET /health` → `{ status, version, timestamp, checks }`
- [ ] `.gitignore` with secrets excluded
- [ ] `alembic/` or equivalent migration setup

---

## 🤝 Git-Ready Workflow

When you ask for a "git-ready zip" or "commit-ready" output, Claude will:

```bash
# 1. Scaffold all files in /home/claude/<project>/
# 2. Run:
cd /home/claude/<project>
git init
git add .
git commit -m "feat: initial backend scaffold"

# 3. Package:
cd /home/claude
zip -r <project>.zip <project>/

# 4. Present the zip via present_files
```

---

## 💡 Example Prompts

```
"Build a FastAPI REST API with PostgreSQL, JWT auth, Redis caching, and Docker. Give me a zip for git."

"Add Kafka event streaming to my existing FastAPI service. Consumer and producer both."

"Build an agentic SOC pipeline: Detection agent → Triage agent → HITL approval → Remediation agent."

"Write comprehensive tests for the resource CRUD API including unit, integration, and e2e."

"Set up GitHub Actions CI with PostgreSQL service, run tests, build Docker image on merge to main."

"Add Prometheus metrics, OpenTelemetry tracing, and structured JSON logging to my FastAPI app."

"Build a WebSocket chat room server with JWT auth and room management in FastAPI."

"Create a Celery worker with beat schedule for report generation, with retry and DLQ handling."
```

---

## 📝 Notes

- The `agentic.md` reference includes the **Bead Memory** architecture for multi-tier agent memory (working → episodic → semantic → long-term) and the **HITL approval** pattern for human-in-the-loop agentic workflows.
- All Python code targets **Python 3.12+** with full type annotations.
- The skill is framework-agnostic — it will adapt patterns to FastAPI, Express, NestJS, or Go based on your project context.
- Reference files are loaded **on demand** — Claude reads only what's needed for your specific request.

---

## 📄 License

MIT — free to use, adapt, and extend in your own Claude skill library.
