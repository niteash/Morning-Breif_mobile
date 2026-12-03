from datetime import datetime, timedelta, timezone

import pytest

from app.services.news.publisher_rights import (
    PublisherPermissionUnavailable,
    active_records_for_sources,
    assert_story_permissions_active,
    bind_import_retention,
    briefing_permissions_active,
    permission_is_active,
)


NOW = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)


def record(**changes):
    value = {
        "id": "11111111-1111-4111-8111-111111111111",
        "source_id": "licensed_source",
        "status": "verified",
        "effective_at": (NOW - timedelta(days=1)).isoformat(),
        "expires_at": (NOW + timedelta(days=30)).isoformat(),
        "revoked_at": None,
        "commercial_ai_summary_allowed": True,
        "burmese_translation_allowed": True,
        "tts_audio_allowed": True,
        "advertising_supported_allowed": True,
        "paid_subscription_allowed": True,
        "raw_excerpt_retention_days": 20,
        "generated_artifact_retention_days": 45,
        "metadata_retention_days": 300,
    }
    value.update(changes)
    return value


class Query:
    def __init__(self, rows): self.rows = rows
    def table(self, _): return self
    def select(self, _): return self
    def in_(self, column, values):
        self.rows = [row for row in self.rows if str(row.get(column)) in set(values)]
        return self
    def execute(self): return type("Response", (), {"data": self.rows})()


def test_permission_requires_every_commercial_distribution_right():
    assert permission_is_active(record(), NOW)
    for field in (
        "commercial_ai_summary_allowed", "burmese_translation_allowed",
        "tts_audio_allowed", "advertising_supported_allowed", "paid_subscription_allowed",
    ):
        assert not permission_is_active(record(**{field: False}), NOW)
    assert not permission_is_active(record(status="revoked"), NOW)
    assert not permission_is_active(record(revoked_at=NOW.isoformat()), NOW)
    assert not permission_is_active(record(expires_at=NOW.isoformat()), NOW)


def test_import_retention_is_server_derived_and_honors_stricter_publisher_limits():
    bound = bind_import_retention({"title": "Original"}, record(), NOW)
    assert bound["permission_record_id"] == record()["id"]
    assert datetime.fromisoformat(bound["excerpt_expires_at"]) == NOW + timedelta(days=20)
    assert datetime.fromisoformat(bound["metadata_expires_at"]) == NOW + timedelta(days=300)
    capped = bind_import_retention({}, record(raw_excerpt_retention_days=31), NOW)
    assert datetime.fromisoformat(capped["excerpt_expires_at"]) == NOW + timedelta(days=30)


def test_source_resolution_treats_latest_revocation_as_a_fence():
    old = record(id="22222222-2222-4222-8222-222222222222")
    revoked = record(id="33333333-3333-4333-8333-333333333333",
                     effective_at=NOW.isoformat(), status="revoked", revoked_at=NOW.isoformat())
    active = active_records_for_sources({"licensed_source"}, Query([old, revoked]), NOW)
    assert active == {}


def test_generation_revalidates_exact_permission_record_ids():
    source = {"permission_record_id": record()["id"]}
    categories = [{"stories": [{**source, "supporting_sources": []}]}]
    assert_story_permissions_active(categories, Query([record()]), NOW)
    with pytest.raises(PublisherPermissionUnavailable):
        assert_story_permissions_active(categories, Query([record(status="suspended")]), NOW)
    with pytest.raises(PublisherPermissionUnavailable):
        assert_story_permissions_active([{"stories": [{"supporting_sources": []}]}], Query([]), NOW)


def test_historical_briefings_remain_compatible_but_new_metadata_honors_revocation():
    assert briefing_permissions_active({"sections": [{"sources": [{"source_id": "old"}]}]}, Query([]), NOW)
    metadata = {"sections": [{"sources": [{"permission_record_id": record()["id"]}]}]}
    assert briefing_permissions_active(metadata, Query([record()]), NOW)
    assert not briefing_permissions_active(metadata, Query([record(status="revoked")]), NOW)
