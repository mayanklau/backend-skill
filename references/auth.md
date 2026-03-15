# Authentication & Authorization Reference

## Auth Model Decision Tree
```
Public API (third-party devs) → API Keys + rate limiting
User-facing web app          → JWT (access + refresh tokens)
Enterprise / SSO             → OAuth2 / OIDC (Google, Azure AD)
Service-to-service           → mTLS or signed JWTs (service accounts)
Admin panel                  → Session + 2FA
```

## JWT Implementation (FastAPI)
```python
# src/auth/jwt.py
from datetime import datetime, timedelta, timezone
from jose import JWTError, jwt
from passlib.context import CryptContext
from ..config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

ACCESS_TOKEN_EXPIRE = timedelta(minutes=15)
REFRESH_TOKEN_EXPIRE = timedelta(days=30)

def create_access_token(user_id: str, roles: list[str]) -> str:
    payload = {
        "sub": user_id,
        "roles": roles,
        "type": "access",
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + ACCESS_TOKEN_EXPIRE,
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")

def create_refresh_token(user_id: str) -> str:
    payload = {
        "sub": user_id,
        "type": "refresh",
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + REFRESH_TOKEN_EXPIRE,
    }
    return jwt.encode(payload, settings.JWT_REFRESH_SECRET, algorithm="HS256")

def verify_token(token: str, expected_type: str = "access") -> dict:
    try:
        secret = settings.JWT_SECRET if expected_type == "access" else settings.JWT_REFRESH_SECRET
        payload = jwt.decode(token, secret, algorithms=["HS256"])
        if payload.get("type") != expected_type:
            raise ValueError("Invalid token type")
        return payload
    except JWTError:
        raise ValueError("Invalid or expired token")

def hash_password(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)
```

## Dependency Injection (FastAPI get_current_user)
```python
# src/deps.py
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from .auth.jwt import verify_token
from .repositories.user_repo import UserRepository

bearer_scheme = HTTPBearer()

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    user_repo: UserRepository = Depends(get_user_repo),
) -> User:
    token = credentials.credentials
    try:
        payload = verify_token(token, expected_type="access")
    except ValueError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    
    user = await user_repo.get_by_id(payload["sub"])
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user

def require_roles(*roles: str):
    async def check(user: User = Depends(get_current_user)) -> User:
        if not any(r in user.roles for r in roles):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return user
    return check
```

## Auth Endpoints
```python
# POST /auth/register
# POST /auth/login  → { access_token, refresh_token, token_type: "bearer", expires_in: 900 }
# POST /auth/refresh → { access_token, expires_in }
# POST /auth/logout  → invalidate refresh token in DB/Redis
# GET  /auth/me      → current user profile

@router.post("/login")
async def login(body: LoginRequest, auth_service: AuthService = Depends()):
    tokens = await auth_service.login(email=body.email, password=body.password)
    return {
        "access_token": tokens.access_token,
        "refresh_token": tokens.refresh_token,
        "token_type": "bearer",
        "expires_in": 900,  # seconds
    }
```

## OAuth2 / OIDC (Google SSO)
```python
# src/auth/oauth.py
from authlib.integrations.httpx_client import AsyncOAuth2Client

async def get_google_user(code: str, redirect_uri: str) -> dict:
    async with AsyncOAuth2Client(
        client_id=settings.GOOGLE_CLIENT_ID,
        client_secret=settings.GOOGLE_CLIENT_SECRET,
    ) as client:
        token = await client.fetch_token(
            "https://oauth2.googleapis.com/token",
            code=code,
            redirect_uri=redirect_uri,
        )
        resp = await client.get("https://www.googleapis.com/oauth2/v2/userinfo")
        return resp.json()
```

## RBAC (Role-Based Access Control)
```python
# Roles: super_admin, admin, manager, user, readonly
# Permissions are derived from roles, not stored per-user

ROLE_PERMISSIONS = {
    "super_admin": {"*"},  # all
    "admin": {"read:users", "write:users", "read:resources", "write:resources"},
    "manager": {"read:resources", "write:resources"},
    "user": {"read:resources", "write:own_resources"},
    "readonly": {"read:resources"},
}

def has_permission(user: User, permission: str) -> bool:
    for role in user.roles:
        perms = ROLE_PERMISSIONS.get(role, set())
        if "*" in perms or permission in perms:
            return True
    return False
```

## API Key Auth
```python
# src/auth/api_key.py
import secrets
import hashlib
from fastapi.security import APIKeyHeader

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

def generate_api_key() -> tuple[str, str]:
    """Returns (raw_key, hashed_key). Store only hashed."""
    raw = f"sk_{secrets.token_urlsafe(32)}"
    hashed = hashlib.sha256(raw.encode()).hexdigest()
    return raw, hashed

async def get_api_key_user(
    api_key: str | None = Depends(api_key_header),
    repo: ApiKeyRepository = Depends(),
) -> User:
    if not api_key:
        raise HTTPException(401, "API key required")
    hashed = hashlib.sha256(api_key.encode()).hexdigest()
    key_record = await repo.get_by_hash(hashed)
    if not key_record or key_record.is_revoked:
        raise HTTPException(401, "Invalid API key")
    return key_record.user
```

## Refresh Token Rotation
```python
# Store refresh tokens in DB/Redis with:
# - user_id, token_hash, family_id, created_at, expires_at, is_revoked
# On refresh:
#   1. Verify token is valid and not revoked
#   2. Revoke the used token
#   3. Issue new access + refresh token pair
#   4. If token already revoked → revoke ENTIRE family (token reuse attack)
```

## Security Headers Middleware
```python
from starlette.middleware.base import BaseHTTPMiddleware

class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response
```

## Password Policy
- Minimum 12 characters
- At least 1 uppercase, 1 lowercase, 1 digit, 1 special char
- bcrypt with cost factor 12 (not MD5, not SHA-1)
- Never store plaintext, never log passwords
- Rate limit login attempts: 5 per minute per IP, 10 per hour per account
- Lock account after 10 failed attempts with exponential backoff
