"""Service-only publisher permission resolution and retention calculations."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.lib.supabase import admin_supabase


PERMISSION_FIELDS = (
    "id,source_id,status,effective_at,expires_at,revoked_at,"
    "commercial_ai_summary_allowed,burmese_translation_allowed,"
    "tts_audio_allowed,advertising_supported_allowed,paid_subscription_allowed,"
    "raw_excerpt_retention_days,generated_artifact_retention_days,"
    "metadata_retention_days"
)


class PublisherPermissionUnavailable(RuntimeError):
    """Fail-closed signal that publisher rights are missing or no longer active."""


def _utc(value: str | datetime | None) -> datetime | None:
    if value is None:
        return None
    try:
        parsed = value if isinstance(value, datetime) else datetime.fromisoformat(
            str(value).replace("Z", "+00:00")
        )
    except (TypeError, ValueError, OverflowError):
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def permission_is_active(record: dict, at: datetime | None = None) -> bool:
    at = (at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    effective = _utc(record.get("effective_at"))
    expires = _utc(record.get("expires_at"))
    revoked = _utc(record.get("revoked_at"))
    required = (
        "commercial_ai_summary_allowed",
        "burmese_translation_allowed",
        "tts_audio_allowed",
        "advertising_supported_allowed",
        "paid_subscription_allowed",
    )
    return bool(
        record.get("status") == "verified"
        and effective is not None
        and effective <= at
        and (expires is None or expires > at)
        and (revoked is None or revoked > at)
        and all(record.get(field) is True for field in required)
    )


def _query_records(database, *, record_ids: set[str] | None = None,
                   source_ids: set[str] | None = None) -> list[dict]:
    query = database.table("publisher_permission_records").select(PERMISSION_FIELDS)
    if record_ids is not None:
        if not record_ids:
            return []
        query = query.in_("id", sorted(record_ids))
    if source_ids is not None:
        if not source_ids:
            return []
        query = query.in_("source_id", sorted(source_ids))
    return query.execute().data or []


def active_records_for_sources(source_ids: set[str], database=admin_supabase,
                               at: datetime | None = None) -> dict[str, dict]:
    """Return one newest active record per source; never infer permission from RSS registration."""
    at = (at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    records = _query_records(database, source_ids=source_ids)
    latest: dict[str, dict] = {}
    for record in sorted(records, key=lambda item: (
        _utc(item.get("effective_at")) or datetime.min.replace(tzinfo=timezone.utc),
        str(item.get("id") or ""),
    ), reverse=True):
        source_id = str(record.get("source_id") or "")
        if source_id and source_id not in latest:
            latest[source_id] = record
    # A later suspended/revoked/expired record fences every older approval.
    return {
        source_id: record for source_id, record in latest.items()
        if permission_is_active(record, at)
    }


def bind_import_retention(row: dict, record: dict,
                          ingested_at: datetime | None = None) -> dict:
    """Add only server-derived permission/expiry fields to a validated insert row."""
    ingested_at = (ingested_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if not permission_is_active(record, ingested_at):
        raise PublisherPermissionUnavailable("publisher_permission_inactive")
    excerpt_days = min(30, int(record["raw_excerpt_retention_days"]))
    metadata_days = min(365, int(record["metadata_retention_days"]))
    if excerpt_days < 1 or metadata_days < excerpt_days:
        raise PublisherPermissionUnavailable("publisher_retention_invalid")
    return {
        **row,
        "permission_record_id": record["id"],
        "excerpt_expires_at": (ingested_at + timedelta(days=excerpt_days)).isoformat(),
        "metadata_expires_at": (ingested_at + timedelta(days=metadata_days)).isoformat(),
    }


def assert_story_permissions_active(categories: list[dict], database=admin_supabase,
                                    at: datetime | None = None) -> dict[str, dict]:
    """Revalidate every selected and supporting source immediately before paid work."""
    stories = [
        source
        for group in categories
        for story in group.get("stories", [])
        for source in (story, *story.get("supporting_sources", []))
    ]
    record_ids = {str(story.get("permission_record_id") or "") for story in stories}
    if "" in record_ids or not record_ids:
        raise PublisherPermissionUnavailable("publisher_permission_record_missing")
    records = {str(row.get("id")): row for row in _query_records(database, record_ids=record_ids)}
    if set(records) != record_ids or any(not permission_is_active(records[item], at) for item in record_ids):
        raise PublisherPermissionUnavailable("publisher_permission_revoked_or_expired")
    current = active_records_for_sources(
        {str(record["source_id"]) for record in records.values()}, database, at
    )
    if any(str(current.get(record["source_id"], {}).get("id")) != str(record["id"])
           for record in records.values()):
        raise PublisherPermissionUnavailable("publisher_permission_superseded")
    return records


def generated_retention_days(categories: list[dict], database=admin_supabase,
                             at: datetime | None = None) -> int:
    records = assert_story_permissions_active(categories, database, at)
    days = [int(record["generated_artifact_retention_days"]) for record in records.values()]
    if not days or min(days) < 1:
        raise PublisherPermissionUnavailable("publisher_retention_invalid")
    return min(90, min(days))


def metadata_permission_ids(metadata: dict | None) -> set[str]:
    if not isinstance(metadata, dict):
        return set()
    return {
        str(source.get("permission_record_id"))
        for section in metadata.get("sections", []) if isinstance(section, dict)
        for source in section.get("sources", []) if isinstance(source, dict)
        if source.get("permission_record_id")
    }


def briefing_permissions_active(metadata: dict | None, database=admin_supabase,
                                at: datetime | None = None) -> bool:
    """Historical metadata without record IDs remains readable; new artifacts fail closed."""
    record_ids = metadata_permission_ids(metadata)
    if not record_ids:
        return True
    try:
        records = {str(row.get("id")): row for row in _query_records(database, record_ids=record_ids)}
        current = active_records_for_sources(
            {str(record["source_id"]) for record in records.values()}, database, at
        )
    except Exception:
        return False
    return (
        set(records) == record_ids
        and all(permission_is_active(records[item], at) for item in record_ids)
        and all(str(current.get(record["source_id"], {}).get("id")) == str(record["id"])
                for record in records.values())
    )
