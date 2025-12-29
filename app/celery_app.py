"""
Celery application for background task processing.
Handles document ingestion, periodic scans, and maintenance tasks.
"""

from celery import Celery
from celery.schedules import crontab

from app.config import settings

# Create Celery app
celery_app = Celery(
    "enterprise_knowledge_assistant",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

# Configure Celery
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=1800,  # 30 minutes
    task_soft_time_limit=1500,  # 25 minutes
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=100,
)

# Configure periodic tasks
celery_app.conf.beat_schedule = {
    "scan-shared-drives": {
        "task": "app.tasks.scan_and_ingest_documents",
        "schedule": crontab(minute=f"*/{settings.ingestion_interval_seconds // 60}"),
    },
    "cleanup-old-logs": {
        "task": "app.tasks.cleanup_old_logs",
        "schedule": crontab(hour=2, minute=0),  # Daily at 2 AM
    },
}

# Import tasks to register them
import app.tasks  # noqa

