import json
import logging

from billiard.exceptions import SoftTimeLimitExceeded

from . import job_store, usage
from .assets import collect_assets
from .database import database
from .errors import ApiError

logger = logging.getLogger(__name__)


def run_job(identifier: str) -> None:
    from .operations import execute_operation

    job = job_store.begin(identifier)
    if job is None:
        return
    logger.info(
        "job_started job_id=%s request_id=%s kind=%s attempt=%s",
        identifier,
        job["request_id"],
        job["kind"],
        job["attempt"],
    )
    records: list[tuple] = []
    try:
        with collect_assets() as assets, usage.provider_usage() as records:
            result = execute_operation(job, json.loads(job["payload_json"]))
            with database(write=True) as db:
                if not job_store.complete(db, job, result):
                    return
                assets.commit(db, identifier)
                usage.save(db, identifier, records)
            assets.keep = True
    except ApiError as exc:
        retry_after = float((exc.headers or {}).get("Retry-After", "0"))
        job_store.fail(
            job,
            exc.code,
            str(exc.detail),
            exc.retryable and job["kind"] != "drive_upload",
            retry_after,
            usage_records=records,
        )
    except SoftTimeLimitExceeded:
        job_store.fail(
            job,
            "JOB_TIMEOUT",
            "The job exceeded its time limit.",
            job["kind"] != "drive_upload",
            usage_records=records,
        )
    except Exception as exc:
        logger.error("job_failed job_id=%s type=%s", identifier, type(exc).__name__)
        job_store.fail(job, "JOB_FAILED", "The job could not be completed.", False, usage_records=records)
