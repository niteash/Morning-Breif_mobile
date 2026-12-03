"""Fail-closed commercial news-source licensing and attribution tests."""
from dataclasses import replace
from datetime import datetime, timezone
import uuid

import pytest

from app.services.news import approved_batch
from app.services.news.approved_batch import (
    ApprovedBatchError,
    build_approved_batch,
    validate_approved_batch,
)
from app.services.news.rss_processing import normalize_entry
from app.services.news.rss_processing import licensing_database_fields
from app.services.news.rss_registry import (
    SOURCES,
    article_licensing_metadata,
    commercial_ai_source_exclusion,
    stored_story_commercial_ai_exclusion,
    stored_story_attribution,
)
from app.services.briefing.grounding import validate_grounded_result
from app.services.briefing import pipeline
from app.services.news.safe_rss import extract_feed_excerpt, parse_feed
from app.services.news.manual_ingestion import cap_candidates_per_publisher

NOW = datetime.now(timezone.utc).replace(microsecond=0)
GLOBAL_VOICES = next(source for source in SOURCES if source.source_id == "global_voices")
GOVUK_FCDO = next(source for source in SOURCES if source.source_id == "govuk_fcdo")
LICENSE = "https://creativecommons.org/licenses/by/3.0/"


def _global_voices_item():
    article = normalize_entry({
        "title": "Communities document a major world event",
        "description": "Local authors explain the event with substantive original reporting.",
        "url": "https://globalvoices.org/2026/12/02/example/",
        "published_raw": NOW.isoformat(),
        "author": "Original Author",
        "image_url": "https://globalvoices.org/media/third-party.jpg",
    }, GLOBAL_VOICES, {"world"}, NOW, require_commercial_ai_rights=True)
    assert article
    row = {
        "category_id": "cat-world", "source": article["source"],
        "title": article["title"], "description": article["description"],
        "url": article["url"], "image_url": article["image_url"],
        "author": article["author"], "published_at": article["published_at"],
        "content_hash": article["content_hash"], "title_hash": article["title_hash"],
        **licensing_database_fields(article),
    }
    return {
        "source_id": GLOBAL_VOICES.source_id, "category_slug": "world",
        "topic_group": article["topic_group"], "language": article["language"],
        "publication_date_unknown": False, "licensing": article["licensing"],
        "attribution": article["attribution"], "row": row,
    }


def test_missing_permission_and_revoked_permission_fail_closed():
    legacy = next(source for source in SOURCES if source.source_id == "techcrunch")
    assert commercial_ai_source_exclusion(legacy) == "commercial_ai_permission_unverified"
    revoked = replace(
        GLOBAL_VOICES, permission_status="revoked",
        commercial_ai_summary_allowed=True,
    )
    assert commercial_ai_source_exclusion(revoked) == "commercial_ai_permission_unverified"


def test_verified_publisher_license_is_inherited_without_item_link():
    metadata, reason = article_licensing_metadata(GLOBAL_VOICES, item_license_url=None)
    assert reason is None
    assert metadata["item_rights_verified"] is True
    assert metadata["permission_status"] == "verified_publisher_default"


def test_govuk_ogl_text_is_eligible_but_images_remain_excluded():
    metadata, reason = article_licensing_metadata(GOVUK_FCDO, item_license_url=None)
    assert reason is None
    assert metadata["usage_basis"] == "Open Government Licence v3.0"
    assert metadata["image_rights_status"] == "excluded_third_party_or_unverified"
    assert metadata["publisher_summary_only"] is True


def test_fcdo_feed_rows_are_attributed_as_government_communications():
    article = normalize_entry({
        "title": "UK statement at an international meeting",
        "description": "An official statement issued by the UK government department.",
        "url": "https://www.gov.uk/government/speeches/example-statement",
        "published_raw": NOW.isoformat(),
        "author": None,
    }, GOVUK_FCDO, {"world"}, NOW, require_commercial_ai_rights=True)
    assert article is not None
    assert article["source"] == (
        "UK Foreign, Commonwealth & Development Office"
    )
    assert article["attribution"]["publisher"] == article["source"]
    assert article["attribution"]["original_url"].startswith(
        "https://www.gov.uk/government/"
    )
    assert article["licensing"]["provenance_type"] == (
        "official_government_communication"
    )
    assert GLOBAL_VOICES.provenance_type == "publisher_journalism"


@pytest.mark.parametrize(("kwargs", "expected"), [
    ({"item_license_url": "https://example.com/restricted-license"},
     "item_license_override_unverified"),
    ({"item_license_url": None, "item_rights_text": "All rights reserved"},
     "item_rights_override_restrictive"),
    ({"item_license_url": None, "third_party_text": True},
     "third_party_text_rights_unverified"),
])
def test_item_restrictions_override_publisher_default(kwargs, expected):
    metadata, reason = article_licensing_metadata(GLOBAL_VOICES, **kwargs)
    assert reason == expected
    assert metadata["item_rights_verified"] is False


def test_matching_item_license_remains_eligible():
    metadata, reason = article_licensing_metadata(
        GLOBAL_VOICES, item_license_url=LICENSE
    )
    assert reason is None
    assert metadata["item_rights_verified"] is True


def test_third_party_images_are_excluded_even_when_text_rights_are_verified():
    item = _global_voices_item()
    assert item["row"]["image_url"] is None
    assert item["licensing"]["image_reuse_allowed"] is False
    assert item["attribution"] == {
        "publisher": "Global Voices",
        "author": "Original Author",
        "original_url": "https://globalvoices.org/2026/12/02/example",
        "license_url": LICENSE,
        "adaptation_disclosure": (
            "AI-generated Burmese summary adapted from the linked original."
        ),
    }


def test_publisher_summary_mode_does_not_inherit_embedded_third_party_content():
    entry = {
        "summary": "Publisher-written summary.",
        "content": [{"value": "Third-party full text that must not be inherited."}],
    }
    assert extract_feed_excerpt(entry, include_content=False) == "Publisher-written summary."


def test_known_external_publisher_byline_is_marked_as_third_party_text():
    feed = b'''<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><title>Global Voices</title>
      <item><title>Partner report</title><link>https://globalvoices.org/example</link>
        <description>Substantive partner-supplied reporting.</description>
        <author>Connectas</author><pubDate>Wed, 02 Dec 2026 16:30:05 +0000</pubDate>
      </item>
    </channel></rss>'''
    [entry] = parse_feed(feed, GLOBAL_VOICES)
    assert entry["third_party_text"] is True
    _metadata, reason = article_licensing_metadata(
        GLOBAL_VOICES,
        item_license_url=entry["item_license_url"],
        item_rights_text=entry["item_rights_text"],
        third_party_text=entry["third_party_text"],
    )
    assert reason == "third_party_text_rights_unverified"


def test_approved_write_rejects_incorrect_attribution():
    item = _global_voices_item()
    item["attribution"]["publisher"] = "Incorrect Publisher"
    run_id = str(uuid.uuid4())
    limits = {"per_source": 12, "global": 12, "max_age_hours": 24,
              "source_ids": ["global_voices"], "categories": ["world"]}
    batch, digest = build_approved_batch(
        run_id=run_id, rows=[item], limits=limits, created_at=NOW
    )
    with pytest.raises(ApprovedBatchError, match="snapshot_rows_failed_policy_validation"):
        validate_approved_batch(
            batch, expected_run_id=run_id, expected_digest=digest,
            confirmed_project_ref=approved_batch.STAGING_PROJECT_REF,
            expected_limits=limits, category_ids={"world": "cat-world"}, now=NOW,
        )


def test_approved_write_revalidates_current_permission_after_dry_run(monkeypatch):
    item = _global_voices_item()
    run_id = str(uuid.uuid4())
    limits = {"per_source": 12, "global": 12, "max_age_hours": 24,
              "source_ids": ["global_voices"], "categories": ["world"]}
    batch, digest = build_approved_batch(
        run_id=run_id, rows=[item], limits=limits, created_at=NOW
    )
    revoked = replace(GLOBAL_VOICES, permission_status="revoked")
    monkeypatch.setattr(
        approved_batch, "SOURCES",
        tuple(revoked if source.source_id == "global_voices" else source for source in SOURCES),
    )
    with pytest.raises(ApprovedBatchError, match="current_source_allowlist_differs"):
        validate_approved_batch(
            batch, expected_run_id=run_id, expected_digest=digest,
            confirmed_project_ref=approved_batch.STAGING_PROJECT_REF,
            expected_limits=limits, category_ids={"world": "cat-world"}, now=NOW,
        )


def test_disabled_candidates_record_unresolved_permission_reason():
    for source_id in ("dvb_english", "myanmar_now_english", "cryptoslate"):
        source = next(item for item in SOURCES if item.source_id == source_id)
        assert source.enabled is False
        assert source.disabled_reason == "commercial_ai_permission_unverified"
        assert source.commercial_ai_summary_allowed is False
        assert source.permission_status == "unverified"


def test_rights_verified_but_operationally_unusable_candidates_stay_disabled():
    expected_reasons = {
        "voa_burmese_myanmar": (
            "official_feed_stale_and_item_origin_not_machine_verifiable"
        ),
        "voa_burmese_world": (
            "official_feed_stale_and_item_origin_not_machine_verifiable"
        ),
        "wikinews_world": "official_feed_unavailable",
        "sec_press_releases": (
            "publisher_feed_access_unavailable_and_no_fresh_items"
        ),
    }
    for source_id, reason in expected_reasons.items():
        source = next(item for item in SOURCES if item.source_id == source_id)
        assert source.enabled is False
        assert source.disabled_reason == reason
        assert source.permission_status == "verified_publisher_default"
        assert source.commercial_ai_summary_allowed is True
        assert commercial_ai_source_exclusion(source) == reason


def test_persisted_story_fails_closed_without_durable_licensing_storage():
    assert stored_story_commercial_ai_exclusion({"source": "TechCrunch"}) == (
        "commercial_ai_permission_unverified"
    )
    assert stored_story_commercial_ai_exclusion({"source": "Global Voices"}) == (
        "stored_licensing_metadata_missing_or_stale"
    )
    assert stored_story_commercial_ai_exclusion({"source": "Unknown Publisher"}) == (
        "publisher_not_in_licensing_registry"
    )


def test_verified_attribution_survives_grounded_briefing_metadata():
    item = _global_voices_item()
    story = {"id": "story-1", **item["row"]}
    licensing, attribution = stored_story_attribution(story)
    story.update(licensing=licensing, attribution=attribution)
    categories = [{
        "category": {"id": "cat-world", "name_en": "World", "name_my": "ကမ္ဘာ"},
        "stories": [story],
    }]
    narration = "အတည်ပြုထားသော သတင်းရင်းမြစ်ကို အခြေခံထားသည့် သတင်းအကျဉ်း ဖြစ်ပါသည်။"
    result = validate_grounded_result({
        "title": "ကမ္ဘာ့သတင်း",
        "sections": [{
            "category_id": "cat-world", "source_ids": ["story-1"],
            "narration": narration,
            "story_narrations": [{"source_id": "story-1", "narration": narration}],
        }],
    }, categories)
    source = result["sections"][0]["sources"][0]
    assert source["source_id"] == "global_voices"
    assert source["attribution"] == attribution
    assert source["licensing"]["source_policy_version"] == (
        "republishing:2025-04-09;ai:2026-09-09"
    )


def test_hosted_pipeline_rejects_historical_unverified_story_before_provider(monkeypatch):
    monkeypatch.setenv("APP_ENV", "staging")
    provider = pytest.fail
    monkeypatch.setattr(pipeline, "generate_briefing_script", provider)
    categories = [{
        "category": {"id": "cat-world", "name_en": "World"},
        "stories": [{
            "id": "legacy-story", "title": "Historical story",
            "source": "Global Voices", "url": "https://globalvoices.org/example",
        }],
    }]
    with pytest.raises(pipeline.PipelineStageError) as error:
        pipeline.generate_combined_audio(
            "e726b864-c879-4b8f-9ac1-c5cb73ae8a58", "2026-12-02", categories
        )
    assert error.value.stage == "source_licensing"


def test_commercial_batch_caps_duplicate_publisher_events_at_three():
    candidates = [
        ({"source_id": "global_voices"}, {"source": "Global Voices", "title": str(index)}, {})
        for index in range(5)
    ]
    assert [item[1]["title"] for item in cap_candidates_per_publisher(candidates)] == [
        "0", "1", "2",
    ]
