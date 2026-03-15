# Security Hardening Reference

## OWASP Top 10 Mitigations

### 1. Injection (SQL, NoSQL, Command)
```python
# NEVER: string concatenation in queries
query = f"SELECT * FROM users WHERE email = '{email}'"  # SQL injection risk

# ALWAYS: parameterized queries / ORM
result = await db.execute(select(User).where(User.email == email))

# NEVER: shell=True with user input
subprocess.run(f"convert {filename}", shell=True)  # Command injection

# ALWAYS: explicit args list
subprocess.run(["convert", filename], shell=False, timeout=30)
```

### 2. Broken Authentication → See auth.md

### 3. Sensitive Data Exposure
```python
# Never log sensitive fields
SENSITIVE_FIELDS = {"password", "token", "secret", "credit_card", "ssn", "api_key"}

def sanitize_for_log(data: dict) -> dict:
    return {k: "***REDACTED***" if k.lower() in SENSITIVE_FIELDS else v for k, v in data.items()}

# Never return sensitive fields in API responses
class UserResponse(BaseModel):
    id: UUID
    email: str
    name: str
    # No password_hash, no tokens, no internal IDs
```

### 4. XXE / File Upload
```python
# Validate file type by magic bytes, not extension
import magic  # python-magic

def validate_file(file_bytes: bytes, allowed_types: list[str]) -> bool:
    mime = magic.from_buffer(file_bytes, mime=True)
    return mime in allowed_types

# Limit file size
MAX_UPLOAD_SIZE = 10 * 1024 * 1024  # 10MB

# Never execute uploaded files; store in isolated bucket
# Scan uploads with ClamAV or equivalent
```

### 5. Security Misconfiguration
```python
# settings.py — never have defaults that expose secrets
class Settings(BaseModel):
    DATABASE_URL: str           # No default — must be set
    JWT_SECRET: str             # No default — must be set
    DEBUG: bool = False         # Default off
    CORS_ORIGINS: list[str] = []
    ALLOWED_HOSTS: list[str] = []

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
```

## Input Validation (always validate at boundary)
```python
# Pydantic v2 — strict validation
from pydantic import BaseModel, field_validator, EmailStr
import re

class UserCreate(BaseModel):
    email: EmailStr
    password: str
    name: str

    @field_validator("password")
    @classmethod
    def validate_password(cls, v):
        if len(v) < 12:
            raise ValueError("Password must be at least 12 characters")
        if not re.search(r"[A-Z]", v):
            raise ValueError("Password must contain uppercase letter")
        if not re.search(r"[0-9]", v):
            raise ValueError("Password must contain a digit")
        if not re.search(r"[!@#$%^&*]", v):
            raise ValueError("Password must contain a special character")
        return v

    @field_validator("name")
    @classmethod
    def validate_name(cls, v):
        if not re.match(r"^[a-zA-Z\s'-]{1,100}$", v):
            raise ValueError("Name contains invalid characters")
        return v.strip()
```

## CORS Configuration
```python
from fastapi.middleware.cors import CORSMiddleware

# PRODUCTION — explicit origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,  # ["https://app.example.com"]
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
)

# NEVER allow_origins=["*"] in production with allow_credentials=True
```

## Request ID & Correlation
```python
# src/middleware/request_id.py
import uuid
from starlette.middleware.base import BaseHTTPMiddleware

class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response
```

## Secrets Management
```python
# .env.example (commit this, never .env)
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/dbname
JWT_SECRET=changeme-use-secrets-manager-in-production
JWT_REFRESH_SECRET=changeme-use-secrets-manager-in-production
REDIS_URL=redis://localhost:6379/0

# Production: use AWS Secrets Manager / GCP Secret Manager / HashiCorp Vault
import boto3

def get_secret(secret_name: str) -> str:
    client = boto3.client("secretsmanager", region_name="us-east-1")
    response = client.get_secret_value(SecretId=secret_name)
    return response["SecretString"]
```

## Rate Limiting (defense against brute force)
```python
# Per-IP + Per-user double bucket
from slowapi import Limiter
from slowapi.util import get_remote_address

def get_rate_limit_key(request: Request) -> str:
    user_id = getattr(request.state, "user_id", None)
    return f"{get_remote_address(request)}:{user_id or 'anon'}"

limiter = Limiter(key_func=get_rate_limit_key)

@router.post("/auth/login")
@limiter.limit("5/minute")  # 5 attempts per minute
async def login(request: Request, body: LoginRequest):
    ...
```

## SQL Injection Prevention Checklist
- [ ] Never use string formatting for SQL
- [ ] Always use ORM or parameterized queries
- [ ] Validate all inputs before DB operations
- [ ] Use read-only DB user for reporting queries
- [ ] Enable PostgreSQL row-level security for multi-tenant

## Security Headers
```
Content-Security-Policy: default-src 'self'
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Strict-Transport-Security: max-age=31536000; includeSubDomains
Permissions-Policy: camera=(), microphone=(), geolocation=()
```

## Dependency Security
```bash
# Python
pip install pip-audit
pip-audit  # scan for known vulnerabilities

# Node.js
npm audit
npm audit fix

# Docker
docker scan myimage:latest
# or use Trivy:
trivy image myimage:latest
```

## .gitignore — Security Essentials
```
.env
.env.*
!.env.example
*.pem
*.key
*.p12
secrets/
.aws/credentials
```
