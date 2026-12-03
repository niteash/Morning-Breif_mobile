"""Leased, bounded retention with Storage deletion before database redaction."""
import logging
import os
import re
import shutil
import tempfile
import time
from pathlib import Path
from uuid import UUID

from app.lib.supabase import admin_supabase
from app.services.account_deletion import account_is_active

logger = logging.getLogger(__name__)
_SAFE_ERROR = re.compile(r"^[a-z0-9_]{1,64}$")


def _safe_audio_path(owner_id: str, path: str) -> bool:
    try:
        owner = str(UUID(owner_id))
    except (TypeError, ValueError, AttributeError):
        return False
    return bool(
        isinstance(path, str)
        and path.startswith(owner + "/")
        and not any(part in ("", ".", "..") for part in path.split("/"))
        and not any(char in path for char in ("%", "?", "#", "\\"))
    )


def _fail_job(job: dict, code: str) -> None:
    safe_code = code if _SAFE_ERROR.fullmatch(code) else "retention_failure"
    admin_supabase.rpc("fail_content_retention_job", {
        "p_job_id": job["id"], "p_lease_token": job["lease_token"],
        "p_error_code": safe_code,
    }).execute()


def process_content_retention_job(job: dict) -> bool:
    required = {"id", "job_type", "lease_token", "owner_id", "storage_path"}
    if not isinstance(job, dict) or not required.issubset(job):
        raise RuntimeError("Invalid content retention job")
    storage_deleted = False
    try:
        if job["job_type"] in {"briefing_audio", "orphan_audio"}:
            if not _safe_audio_path(job["owner_id"], job["storage_path"]):
                _fail_job(job, "unsafe_storage_path")
                return False
            # A deletion marker owns all account cleanup and must win races.
            if not account_is_active(job["owner_id"]):
                _fail_job(job, "account_deletion_priority")
                return False
            admin_supabase.storage.from_("briefings").remove([job["storage_path"]])
            storage_deleted = True
        accepted = admin_supabase.rpc("complete_content_retention_job", {
            "p_job_id": job["id"], "p_lease_token": job["lease_token"],
            "p_storage_deleted": storage_deleted,
        }).execute().data
        if accepted is not True:
            raise RuntimeError("Retention lease lost")
        return True
    except Exception as error:
        logger.warning("Content retention deferred: job_type=%s error_type=%s",
                       job.get("job_type"), type(error).__name__)
        try:
            _fail_job(job, "storage_delete_failed" if job.get("job_type") in {
                "briefing_audio", "orphan_audio"
            } else "database_cleanup_failed")
        except Exception:
            logger.warning("Content retention lease will expire")
        return False


def purge_temporary_provider_files(*, maximum_age_seconds: int = 86400,
                                   limit: int = 50, now: float | None = None) -> int:
    """Remove only NayThit's private provider temp directories older than 24 hours."""
    if maximum_age_seconds < 86400 or not 1 <= limit <= 100:
        raise ValueError("Unsafe temporary retention bounds")
    current = time.time() if now is None else now
    removed = 0
    root = Path(tempfile.gettempdir()).resolve()
    for path in sorted(root.glob("morning-brief-*")):
        if removed >= limit:
            break
        try:
            resolved = path.resolve(strict=True)
            if path.is_symlink() or not resolved.is_dir() or resolved.parent != root:
                continue
            if current - resolved.stat().st_mtime < maximum_age_seconds:
                continue
            shutil.rmtree(resolved)
            removed += 1
        except (FileNotFoundError, OSError):
            continue
    return removed


def run_content_retention(*, max_jobs: int = 100) -> dict:
    if not 1 <= max_jobs <= 500:
        raise ValueError("Content retention batch is outside allowed bounds")
    counts = {"claimed": 0, "completed": 0, "deferred": 0, "temporary_files": 0}
    remaining = max_jobs
    while remaining:
        batch = min(25, remaining)
        jobs = admin_supabase.rpc("claim_content_retention", {
            "p_limit": batch, "p_lease_seconds": 300,
        }).execute().data or []
        if not isinstance(jobs, list):
            raise RuntimeError("Invalid content retention claim response")
        if not jobs:
            break
        counts["claimed"] += len(jobs)
        for job in jobs:
            if process_content_retention_job(job):
                counts["completed"] += 1
            else:
                counts["deferred"] += 1
        remaining -= len(jobs)
        if len(jobs) < batch:
            break
    counts["temporary_files"] = purge_temporary_provider_files()
    return counts


def run_retention() -> dict:
    values = {
        'p_request_days': int(os.getenv('GENERATION_REQUEST_RETENTION_DAYS', '30')),
        'p_notification_days': int(os.getenv('NOTIFICATION_RETENTION_DAYS', '30')),
        'p_billing_days': int(os.getenv('BILLING_EVENT_RETENTION_DAYS', '90')),
        'p_deletion_days': int(os.getenv('DELETION_JOB_RETENTION_DAYS', '30')),
    }
    result = admin_supabase.rpc('run_production_retention', values).execute().data
    if not isinstance(result, dict):
        raise RuntimeError('Invalid retention response')
    result["content"] = run_content_retention(
        max_jobs=int(os.getenv("CONTENT_RETENTION_MAX_JOBS", "100"))
    )
    logger.info('Retention completed counts=%s', result)
    return result
