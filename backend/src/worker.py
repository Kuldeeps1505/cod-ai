import logging
import os

from celery import Celery
from celery.signals import worker_process_init, worker_process_shutdown
from dotenv import load_dotenv

from . import job_store
from .database import start_pool, stop_pool
from .telemetry import configure_logs
from .tracing import configure_tracing

load_dotenv()
logger = logging.getLogger(__name__)
app = Celery("codai", broker=os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0"))
app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    task_ignore_result=True,
    worker_hijack_root_logger=False,
    visibility_timeout=900,
    task_default_queue="maintenance",
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_soft_time_limit=540,
    task_time_limit=600,
    worker_prefetch_multiplier=1,
    broker_connection_timeout=3,
    broker_transport_options={"visibility_timeout": 900, "socket_timeout": 2, "socket_connect_timeout": 2},
    beat_schedule={"dispatch-pending-jobs": {"task": "codai.drain", "schedule": 5.0}},
)


@worker_process_init.connect
def open_worker_database(**kwargs):
    configure_logs()
    configure_tracing()
    start_pool()


@worker_process_shutdown.connect
def close_worker_database(**kwargs):
    stop_pool()


@app.task(name="codai.execute")
def execute(identifier: str):
    from .job_runner import run_job

    run_job(identifier)


def dispatch(identifier: str | None = None) -> None:
    for job_id, kind in job_store.reserve_dispatch(identifier):
        try:
            execute.apply_async(args=[job_id], queue=job_store.QUEUES[kind], retry=False)
        except Exception as exc:
            # The database row remains dispatchable after the reservation expires.
            logger.warning("job_dispatch_deferred job_id=%s type=%s", job_id, type(exc).__name__)


@app.task(name="codai.drain", soft_time_limit=45, time_limit=60)
def drain():
    job_store.recover()
    dispatch()
