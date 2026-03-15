# Message Queues & Event-Driven Reference

## Decision Tree
```
Need durable, ordered, high-throughput event streaming? → Kafka
Simple task queue, background jobs, retries?           → Celery (Python) / BullMQ (Node)
Microservice RPC or pub/sub with routing?              → RabbitMQ
Serverless event triggers?                             → AWS SQS / GCP Pub/Sub
```

## Kafka Setup (Python — aiokafka)
```python
# src/messaging/kafka_producer.py
from aiokafka import AIOKafkaProducer
import json, asyncio
from ..config import settings

class KafkaProducer:
    def __init__(self):
        self._producer: AIOKafkaProducer | None = None

    async def start(self):
        self._producer = AIOKafkaProducer(
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            value_serializer=lambda v: json.dumps(v).encode(),
            compression_type="gzip",
            acks="all",  # Wait for all replicas
            enable_idempotence=True,  # Exactly-once semantics
        )
        await self._producer.start()

    async def stop(self):
        if self._producer:
            await self._producer.stop()

    async def publish(self, topic: str, event: dict, key: str | None = None) -> None:
        await self._producer.send_and_wait(
            topic,
            value=event,
            key=key.encode() if key else None,
        )

kafka_producer = KafkaProducer()
```

```python
# src/messaging/kafka_consumer.py
from aiokafka import AIOKafkaConsumer
import json, asyncio

class KafkaConsumer:
    def __init__(self, topics: list[str], group_id: str, handler):
        self.topics = topics
        self.group_id = group_id
        self.handler = handler
        self._consumer: AIOKafkaConsumer | None = None

    async def start(self):
        self._consumer = AIOKafkaConsumer(
            *self.topics,
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            group_id=self.group_id,
            value_deserializer=lambda m: json.loads(m.decode()),
            auto_offset_reset="earliest",
            enable_auto_commit=False,  # Manual commit for reliability
        )
        await self._consumer.start()
        asyncio.create_task(self._consume())

    async def _consume(self):
        async for msg in self._consumer:
            try:
                await self.handler(msg.value)
                await self._consumer.commit()
            except Exception as e:
                logger.error(f"Failed to process message: {e}", extra={"topic": msg.topic})
                # Dead-letter queue logic here

    async def stop(self):
        if self._consumer:
            await self._consumer.stop()
```

## Event Schema (always version events)
```python
# src/messaging/events.py
from pydantic import BaseModel
from datetime import datetime, timezone
from uuid import UUID, uuid4

class BaseEvent(BaseModel):
    event_id: UUID = uuid4()
    event_type: str
    schema_version: str = "1.0"
    timestamp: datetime = datetime.now(timezone.utc)
    source_service: str
    correlation_id: str | None = None

class ResourceCreatedEvent(BaseEvent):
    event_type: str = "resource.created"
    resource_id: UUID
    user_id: UUID
    name: str
```

## Kafka Topic Naming Convention
```
{domain}.{entity}.{event}
Examples:
  soc.alert.detected
  soc.threat.enriched
  auth.user.registered
  billing.invoice.paid
```

## Celery (Python background tasks)
```python
# src/workers/celery_app.py
from celery import Celery
from kombu import Queue
from ..config import settings

celery_app = Celery(
    "worker",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["src.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    task_track_started=True,
    task_acks_late=True,           # Ack after completion, not on receipt
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,  # One task at a time per worker
    task_queues=(
        Queue("high", routing_key="high"),
        Queue("default", routing_key="default"),
        Queue("low", routing_key="low"),
    ),
    task_default_queue="default",
)

# src/workers/tasks.py
from .celery_app import celery_app
import logging

logger = logging.getLogger(__name__)

@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    queue="default",
    name="process_report",
)
def process_report(self, report_id: str):
    try:
        logger.info(f"Processing report {report_id}")
        # Do work...
        return {"status": "completed", "report_id": report_id}
    except Exception as exc:
        logger.error(f"Report processing failed: {exc}")
        raise self.retry(exc=exc, countdown=2 ** self.request.retries)
```

## BullMQ (Node.js/TypeScript)
```typescript
// src/queues/reportQueue.ts
import { Queue, Worker, QueueEvents } from 'bullmq';
import { Redis } from 'ioredis';

const connection = new Redis(process.env.REDIS_URL!);

export const reportQueue = new Queue('reports', {
  connection,
  defaultJobOptions: {
    attempts: 3,
    backoff: { type: 'exponential', delay: 1000 },
    removeOnComplete: 100,
    removeOnFail: 500,
  },
});

export const reportWorker = new Worker(
  'reports',
  async (job) => {
    const { reportId } = job.data;
    await job.updateProgress(10);
    // Do work...
    await job.updateProgress(100);
    return { status: 'completed' };
  },
  { connection, concurrency: 5 }
);

reportWorker.on('failed', (job, err) => {
  console.error(`Job ${job?.id} failed:`, err.message);
});
```

## RabbitMQ (aio-pika)
```python
# src/messaging/rabbitmq.py
import aio_pika
import json
from ..config import settings

async def get_rabbitmq_channel():
    connection = await aio_pika.connect_robust(settings.RABBITMQ_URL)
    return await connection.channel()

async def publish_message(exchange_name: str, routing_key: str, message: dict):
    channel = await get_rabbitmq_channel()
    exchange = await channel.declare_exchange(exchange_name, aio_pika.ExchangeType.TOPIC, durable=True)
    await exchange.publish(
        aio_pika.Message(
            body=json.dumps(message).encode(),
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
        ),
        routing_key=routing_key,
    )
```

## Dead Letter Queue Pattern
```python
# Always configure a DLQ for failed messages
# Kafka: separate topic (e.g., soc.alert.detected.dlq)
# RabbitMQ: x-dead-letter-exchange argument on queue declaration
# Celery: Use a separate "failed" queue with manual inspection

# Monitor DLQ size as an alert metric
# Replay DLQ messages after fixing the bug
```

## Outbox Pattern (prevent dual-write problem)
```python
# The problem: you update DB and publish event — if either fails, you have inconsistency
# Solution: Write event to DB outbox table atomically, then a separate process publishes

# 1. In your service, write to DB and outbox in same transaction:
async def create_resource(data, db: AsyncSession):
    resource = await resource_repo.create(data)
    await outbox_repo.create(OutboxEvent(
        aggregate_id=str(resource.id),
        event_type="resource.created",
        payload=resource.model_dump_json(),
    ), db=db)
    await db.commit()

# 2. Background worker polls outbox and publishes to Kafka/RabbitMQ, then marks as published
```
