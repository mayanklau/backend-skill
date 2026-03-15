# Background Workers & Scheduled Tasks Reference

## FastAPI Background Tasks (lightweight, same process)
```python
from fastapi import BackgroundTasks

@router.post("/reports")
async def generate_report(
    body: ReportRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
):
    # Return immediately, process in background
    job_id = str(uuid4())
    background_tasks.add_task(
        report_service.generate,
        job_id=job_id,
        user_id=current_user.id,
        params=body,
    )
    return {"job_id": job_id, "status": "queued"}

# Note: Only use for short tasks (<30s). For long tasks, use Celery/BullMQ.
```

## Celery Full Setup (see messaging.md for basics)
```python
# src/workers/tasks/report_tasks.py
from ..celery_app import celery_app
from ...services.report_service import ReportService
from ...database import get_sync_db

@celery_app.task(
    bind=True,
    name="generate_report",
    max_retries=3,
    default_retry_delay=60,
    queue="high",
    soft_time_limit=300,   # 5 min soft limit (raises SoftTimeLimitExceeded)
    time_limit=360,         # 6 min hard kill
)
def generate_report(self, job_id: str, user_id: str, params: dict):
    with get_sync_db() as db:
        service = ReportService(db)
        try:
            service.update_job_status(job_id, "running")
            result = service.generate_report(user_id=user_id, params=params)
            service.update_job_status(job_id, "completed", result=result)
            return result
        except SoftTimeLimitExceeded:
            service.update_job_status(job_id, "timed_out")
            raise
        except Exception as exc:
            service.update_job_status(job_id, "failed", error=str(exc))
            raise self.retry(exc=exc)

# Trigger from API:
# task = generate_report.apply_async(args=[job_id, user_id, params.dict()], countdown=0)
# task.id → Celery task ID for polling
```

## Celery Beat (Scheduled Tasks)
```python
# src/workers/celery_app.py — add schedule
celery_app.conf.beat_schedule = {
    "cleanup-expired-sessions": {
        "task": "cleanup_sessions",
        "schedule": 3600.0,  # Every hour
    },
    "daily-report-digest": {
        "task": "send_report_digest",
        "schedule": crontab(hour=8, minute=0),  # Daily 8am UTC
    },
    "threat-intel-refresh": {
        "task": "refresh_threat_intel",
        "schedule": crontab(minute="*/15"),  # Every 15 min
    },
}

# Run beat scheduler: celery -A src.workers.celery_app beat -l info
```

## Job Status Tracking
```python
# src/models/job.py
class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    CANCELLED = "cancelled"

class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    type: Mapped[str]
    status: Mapped[str] = mapped_column(default="queued")
    user_id: Mapped[UUID]
    params: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict | None] = mapped_column(JSON)
    error: Mapped[str | None]
    started_at: Mapped[datetime | None]
    completed_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

# Polling endpoint
@router.get("/jobs/{job_id}")
async def get_job_status(job_id: UUID, db: AsyncSession = Depends(get_db)):
    job = await job_repo.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return {"id": str(job.id), "status": job.status, "result": job.result, "error": job.error}
```

## APScheduler (in-process scheduler, no Redis)
```python
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

scheduler = AsyncIOScheduler(timezone="UTC")

@scheduler.scheduled_job(CronTrigger(minute="*/5"))
async def refresh_cache():
    await cache_service.warm_up()

# In lifespan:
@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler.start()
    yield
    scheduler.shutdown()
```

## Async Task Queue (Redis Streams — lightweight alternative to Celery)
```python
# src/queue/redis_queue.py
import redis.asyncio as redis
import json
from uuid import uuid4

class RedisQueue:
    def __init__(self, client: redis.Redis, stream_name: str):
        self.client = client
        self.stream_name = stream_name

    async def enqueue(self, task_type: str, payload: dict) -> str:
        task_id = str(uuid4())
        await self.client.xadd(
            self.stream_name,
            {"task_id": task_id, "type": task_type, "payload": json.dumps(payload)},
        )
        return task_id

    async def consume(self, group: str, consumer: str, count: int = 10):
        try:
            await self.client.xgroup_create(self.stream_name, group, mkstream=True, id="0")
        except redis.ResponseError:
            pass  # Group exists
        
        messages = await self.client.xreadgroup(
            groupname=group, consumername=consumer,
            streams={self.stream_name: ">"}, count=count, block=5000,
        )
        return messages or []

    async def ack(self, group: str, message_id: str):
        await self.client.xack(self.stream_name, group, message_id)
```
