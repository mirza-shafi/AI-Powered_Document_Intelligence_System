"""Celery application: document pipeline task, stuck-job recovery and a smoke-test task."""

from celery import Celery

from app.core.config import get_settings
from app.core.logging import configure_logging

_settings = get_settings()
configure_logging(_settings.log_level)

celery_app = Celery(
    "docintel",
    broker=_settings.celery_broker_url,
    backend=_settings.celery_result_backend,
    include=["app.workers.tasks"],
)
celery_app.conf.update(
    task_serializer="json",  # never pickle: messages could come from anyone who reaches the broker
    accept_content=["json"],
    result_serializer="json",
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    worker_hijack_root_logger=False,
    broker_connection_retry_on_startup=True,
    result_expires=3600,
    timezone="UTC",
    # Long OCR jobs must not be redelivered while still running; the job claim makes a redelivery a no-op anyway.
    broker_transport_options={"visibility_timeout": 6 * 3600},
    # A file that hangs a decoder must not hold a worker forever: the soft limit raises inside the task
    # (the pipeline fails the job with PROCESSING_TIMEOUT); the hard limit kills the process after a grace.
    task_soft_time_limit=_settings.job_soft_time_limit_seconds,
    task_time_limit=_settings.job_soft_time_limit_seconds + _settings.job_hard_time_limit_grace_seconds,
    # Native libraries (MuPDF, OpenCV, ONNX) can keep memory after a large file; recycle processes.
    worker_max_tasks_per_child=_settings.worker_max_tasks_per_child,
    worker_max_memory_per_child=_settings.worker_max_memory_per_child_kb,
    # Stuck-job sweep. Runs inside the worker (`-B`), so run exactly one worker with -B.
    beat_schedule={
        "recover-stuck-jobs": {"task": "jobs.recover", "schedule": max(60, _settings.job_stale_after_seconds // 3)},
    },
    beat_schedule_filename="/tmp/celerybeat-schedule",
)
