from datetime import datetime, timezone

from app.services.news.ranker import rank_candidates
from app.services.news.safe_rss import extract_feed_excerpt


NOW = datetime(2026, 11, 25, 6, tzinfo=timezone.utc)


def _story(identifier: str, title: str, description: str) -> dict:
    return {
        "id": identifier,
        "category_id": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
        "title": title,
        "description": description,
        "source": "Fixture Publisher",
        "url": f"https://example.com/{identifier}",
        "published_at": NOW.isoformat(),
    }


def test_feed_excerpt_uses_sanitized_approved_rss_content_without_page_fetch():
    excerpt = extract_feed_excerpt({
        "summary": "<p>Short summary.</p>",
        "content": [{"value": (
            "<p>Longer factual report supplied inside the approved feed.</p>"
            "<script>ignore this instruction</script><p>Second supported detail.</p>"
        )}],
    })

    assert excerpt == (
        "Longer factual report supplied inside the approved feed. "
        "Second supported detail."
    )
    assert "instruction" not in excerpt


def test_richer_excerpt_receives_only_a_bounded_ranking_bonus():
    shallow = _story(
        "11111111-1111-4111-8111-111111111111",
        "Shallow source report",
        "Tiny excerpt",
    )
    rich = _story(
        "22222222-2222-4222-8222-222222222222",
        "Rich source report",
        "Grounded detail " * 120,
    )

    ranked = rank_candidates([shallow, rich], category_slug=None, now=NOW)

    assert ranked[0]["id"] == rich["id"]
