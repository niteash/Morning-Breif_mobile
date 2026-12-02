"""Focused safety tests for explicitly scoped staging RSS batches."""
import pytest

from datetime import datetime, timezone

from app.services.news import cli, manual_ingestion, rss_processing
from app.services.news.rss_registry import SOURCES


SCOPED_SOURCES = [
    "the_irrawaddy", "gnlm", "coindesk", "cointelegraph", "decrypt",
    "the_diplomat", "aba_journal",
]
SCOPED_CATEGORIES = ["crypto", "myanmar", "world"]
NOW = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)


def _staging_environment(monkeypatch):
    values = {
        "APP_ENV": "staging",
        "SUPABASE_URL": cli.STAGING_URL,
        "GEMINI_API_KEY": "",
        "AZURE_SPEECH_KEY": "",
        "FIREBASE_SERVICE_ACCOUNT_PATH": "",
        "INGESTION_OPERATOR_IDS": "",
        "SCHEDULER_ENABLED": "false",
        "NEWS_INGESTION_ENABLED": "false",
        "PUSH_DELIVERY_ENABLED": "false",
        "ACCOUNT_DELETION_ENABLED": "false",
        "ACCOUNT_DELETION_WORKER_ENABLED": "false",
        "TRIAL_STAGING_ACCOUNT_ENABLED": "false",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)


def _scope_arguments():
    arguments = []
    for source_id in SCOPED_SOURCES:
        arguments.extend(["--source-id", source_id])
    for category in SCOPED_CATEGORIES:
        arguments.extend(["--category", category])
    return arguments


def test_explicit_scope_accepts_reviewed_sources_and_categories():
    sources, categories = manual_ingestion.resolve_ingestion_scope(
        SCOPED_SOURCES, SCOPED_CATEGORIES,
    )
    assert [source.source_id for source in sources] == SCOPED_SOURCES
    assert categories == frozenset(SCOPED_CATEGORIES)


@pytest.mark.parametrize(
    ("sources", "categories"),
    [
        (["not_in_registry"], ["crypto"]),
        (["coindesk"], ["not_a_category"]),
        (["coindesk"], ["myanmar"]),
        (["coindesk", "coindesk"], ["crypto"]),
        (["the_next_web"], ["technology"]),
    ],
)
def test_explicit_scope_rejects_unknown_or_incompatible_values(sources, categories):
    with pytest.raises(ValueError):
        manual_ingestion.resolve_ingestion_scope(sources, categories)


def test_cli_forwards_only_explicit_category_and_source_scope(monkeypatch):
    _staging_environment(monkeypatch)
    captured = {}

    async def run(**kwargs):
        captured.update(kwargs)
        return {"database_write": {"write_failures": 0}}

    monkeypatch.setattr(cli, "run_manual_ingestion", run)
    arguments = [
        "--environment", "staging", "--dry-run", "--limit-per-feed", "10",
        "--max-inserts", "12", "--max-age-hours", "24", *_scope_arguments(),
    ]
    assert cli.main(arguments) == 0
    assert captured["source_ids"] == SCOPED_SOURCES
    assert captured["category_slugs"] == SCOPED_CATEGORIES
    assert captured["limit_per_feed"] == 10
    assert captured["max_inserts"] == 12
    assert captured["max_age_hours"] == 24


def test_cli_rejects_unknown_source_before_pipeline(monkeypatch):
    _staging_environment(monkeypatch)

    async def forbidden(**_kwargs):
        raise AssertionError("invalid scope must not invoke ingestion")

    monkeypatch.setattr(cli, "run_manual_ingestion", forbidden)
    result = cli.main([
        "--environment", "staging", "--dry-run", "--max-inserts", "12",
        "--source-id", "not_in_registry", "--category", "crypto",
    ])
    assert result == 1


def test_cli_rejects_more_than_twelve_rows_before_pipeline(monkeypatch):
    _staging_environment(monkeypatch)

    async def forbidden(**_kwargs):
        raise AssertionError("unsafe limit must not invoke ingestion")

    monkeypatch.setattr(cli, "run_manual_ingestion", forbidden)
    result = cli.main([
        "--environment", "staging", "--dry-run", "--max-inserts", "13",
        "--source-id", "coindesk", "--category", "crypto",
    ])
    assert result == 1


def test_category_balancer_never_exceeds_twelve_rows():
    candidates = [
        ({"source_id": "coindesk"}, {
            "title": f"story-{index}", "published_at": "2026-11-30T00:00:00+00:00",
            "category_slug": "crypto",
        }, {})
        for index in range(20)
    ]
    assert len(manual_ingestion.select_category_source_balanced(candidates, 12)) == 12


@pytest.mark.parametrize(
    ("source_id", "title", "description"),
    [
        ("gnlm", "30 November 2026", "Volume XIII, Number 225, Monday, 30 November 2026"),
        ("coindesk", "U.S. jobs, Strategy exits MSCI, Nasdaq extends hours: Crypto Week Ahead", None),
        ("coindesk", "Ripple's lending system wins enough votes to bring interest payments to XRP Ledger", None),
    ],
)
def test_narration_quality_rejects_issue_indexes_and_headline_only_articles(
        source_id, title, description):
    source = next(item for item in SOURCES if item.source_id == source_id)
    assert rss_processing.normalize_entry({
        "title": title,
        "description": description,
        "url": f"https://{source.publisher_domain}/quality-fixture",
        "published_raw": NOW.isoformat(),
        "author": None,
        "image_url": None,
    }, source, set(SCOPED_CATEGORIES), NOW) is None
