# REST API Design Reference

## URL Design
```
GET    /resources              # list (paginated)
POST   /resources              # create
GET    /resources/{id}         # get one
PUT    /resources/{id}         # full replace
PATCH  /resources/{id}         # partial update
DELETE /resources/{id}         # delete
POST   /resources/{id}/actions # non-CRUD actions (e.g., /invoices/{id}/send)
```

## Response Envelope (always use this shape)
```json
// Success list
{ "data": [...], "meta": { "total": 100, "page": 1, "limit": 20 } }

// Success single
{ "data": { "id": "...", ... } }

// Error
{ "error": { "code": "VALIDATION_ERROR", "message": "...", "details": [...], "request_id": "..." } }
```

## Status Codes
| Scenario | Code |
|---|---|
| OK / Updated | 200 |
| Created | 201 |
| Accepted (async) | 202 |
| No Content (delete) | 204 |
| Bad Request / Validation | 400 |
| Unauthenticated | 401 |
| Forbidden | 403 |
| Not Found | 404 |
| Conflict (duplicate) | 409 |
| Unprocessable | 422 |
| Rate Limited | 429 |
| Server Error | 500 |

## Pagination (cursor-based preferred for large datasets)
```json
// Cursor-based (prefer for scale)
GET /resources?cursor=eyJpZCI6IjEyMyJ9&limit=20
Response: { "data": [...], "meta": { "next_cursor": "...", "has_more": true } }

// Offset (simpler, small datasets only)
GET /resources?page=2&limit=20
Response: { "data": [...], "meta": { "total": 340, "page": 2, "limit": 20 } }
```

## Filtering & Sorting
```
GET /resources?status=active&created_after=2024-01-01&sort=-created_at,name
```
- Prefix `-` = descending sort
- Multiple sort keys allowed
- Filter params are always AND by default

## Versioning Strategy
```
/api/v1/resources    # URL versioning (recommended for public APIs)
Accept: application/vnd.myapp.v1+json  # Header versioning (alternative)
```

## FastAPI Full Router Template
```python
# src/api/v1/resources.py
from fastapi import APIRouter, Depends, HTTPException, Query, status
from uuid import UUID
from typing import Annotated
from ..services.resource_service import ResourceService
from ..schemas.resource import ResourceCreate, ResourceUpdate, ResourceResponse, ResourceList
from ..deps import get_current_user, get_resource_service
from ..models.user import User

router = APIRouter(prefix="/resources", tags=["resources"])

@router.get("", response_model=ResourceList)
async def list_resources(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    status: str | None = None,
    service: ResourceService = Depends(get_resource_service),
    current_user: User = Depends(get_current_user),
):
    return await service.list(user_id=current_user.id, page=page, limit=limit, status=status)

@router.post("", response_model=ResourceResponse, status_code=status.HTTP_201_CREATED)
async def create_resource(
    body: ResourceCreate,
    service: ResourceService = Depends(get_resource_service),
    current_user: User = Depends(get_current_user),
):
    return await service.create(user_id=current_user.id, data=body)

@router.get("/{resource_id}", response_model=ResourceResponse)
async def get_resource(
    resource_id: UUID,
    service: ResourceService = Depends(get_resource_service),
    current_user: User = Depends(get_current_user),
):
    resource = await service.get_by_id(resource_id)
    if not resource or resource.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Resource not found")
    return resource

@router.patch("/{resource_id}", response_model=ResourceResponse)
async def update_resource(
    resource_id: UUID,
    body: ResourceUpdate,
    service: ResourceService = Depends(get_resource_service),
    current_user: User = Depends(get_current_user),
):
    return await service.update(resource_id=resource_id, user_id=current_user.id, data=body)

@router.delete("/{resource_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_resource(
    resource_id: UUID,
    service: ResourceService = Depends(get_resource_service),
    current_user: User = Depends(get_current_user),
):
    await service.delete(resource_id=resource_id, user_id=current_user.id)
```

## Express Full Router Template
```typescript
// src/routes/resources.ts
import { Router } from 'express';
import { z } from 'zod';
import { asyncHandler } from '../middleware/asyncHandler';
import { authenticate } from '../middleware/auth';
import { ResourceService } from '../services/ResourceService';
import { validate } from '../middleware/validate';

const router = Router();
const service = new ResourceService();

const createSchema = z.object({
  name: z.string().min(1).max(255),
  description: z.string().optional(),
});

router.use(authenticate);

router.get('/', asyncHandler(async (req, res) => {
  const page = Number(req.query.page) || 1;
  const limit = Math.min(Number(req.query.limit) || 20, 100);
  const result = await service.list({ userId: req.user!.id, page, limit });
  res.json(result);
}));

router.post('/', validate(createSchema), asyncHandler(async (req, res) => {
  const resource = await service.create({ userId: req.user!.id, data: req.body });
  res.status(201).json({ data: resource });
}));

export { router as resourceRouter };
```

## Middleware Stack Order (FastAPI/Express)
1. Request ID injection
2. Structured logging (log request + response)
3. CORS
4. Rate limiting
5. Auth (JWT verification)
6. RBAC / permission check
7. Input validation
8. Route handler
9. Error handler (catch-all)

## Rate Limiting Pattern
```python
# FastAPI with slowapi
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)

@router.post("/sensitive")
@limiter.limit("10/minute")
async def sensitive_endpoint(request: Request):
    ...
```

## OpenAPI / Swagger Configuration
```python
app = FastAPI(
    title="My API",
    version="1.0.0",
    description="API description",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)
```
