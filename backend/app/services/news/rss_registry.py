"""Reviewed feed candidates for the manual staging reader.

This registry deliberately does not change the existing scheduler's feed set or
production ingestion settings. Health counters are process-local and are never
used as proof that a source is operational between runs.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
import threading
import time


@dataclass(frozen=True)
class FeedSource:
    source_id: str
    name: str
    url: str
    publisher_domain: str
    primary_category: str
    secondary_categories: tuple[str, ...] = ()
    language: str = "en"
    geographic_relevance: str = "global"
    enabled: bool = True
    fetch_interval_minutes: int = 60
    max_entries: int = 100
    candidate_url: str | None = None
    disabled_reason: str | None = None
    article_domains: tuple[str, ...] = ()
    external_article_urls: bool = False
    usage_basis: str | None = None
    license_url: str | None = None
    commercial_ai_summary_allowed: bool = False
    permission_status: str = "unverified"
    attribution_required: bool = True
    image_reuse_allowed: bool = False
    permission_evidence_reference: str | None = None
    permission_verified_at: str | None = None
    source_policy_version: str | None = None
    item_rights_verification_required: bool = False
    publisher_summary_only: bool = False
    third_party_author_names: tuple[str, ...] = ()
    provenance_type: str = "publisher_content"


SOURCES = (
    FeedSource("hacker_news", "Hacker News", "https://news.ycombinator.com/rss", "news.ycombinator.com", "technology", external_article_urls=True),
    FeedSource("techcrunch", "TechCrunch", "https://techcrunch.com/feed/", "techcrunch.com", "technology", ("business",)),
    FeedSource("the_verge", "The Verge", "https://www.theverge.com/rss/index.xml", "theverge.com", "technology"),
    FeedSource("wired", "Wired", "https://www.wired.com/feed/rss", "wired.com", "technology"),
    FeedSource("ars_technica", "Ars Technica", "https://feeds.arstechnica.com/arstechnica/index", "feeds.arstechnica.com", "technology", article_domains=("arstechnica.com",)),
    FeedSource("mit_technology_review", "MIT Technology Review", "https://www.technologyreview.com/feed/", "technologyreview.com", "technology"),
    FeedSource("venturebeat", "VentureBeat", "https://venturebeat.com/feed/", "venturebeat.com", "technology", ("business",)),
    FeedSource("engadget", "Engadget", "https://www.engadget.com/rss.xml", "engadget.com", "technology"),
    FeedSource("cnet", "CNET", "https://www.cnet.com/rss/all/", "cnet.com", "technology"),
    FeedSource("nyt_technology", "NYT Technology", "https://rss.nytimes.com/services/xml/rss/nyt/Technology.xml", "rss.nytimes.com", "technology", article_domains=("nytimes.com",)),
    FeedSource("dev_community", "DEV Community", "https://dev.to/feed", "dev.to", "technology"),
    FeedSource("the_next_web", "The Next Web", "https://thenextweb.com/latest/feed", "thenextweb.com", "technology",
               enabled=False, candidate_url="https://thenextweb.com/latest/feed",
               disabled_reason="http_404_no_verified_publisher_replacement"),
    FeedSource("slashdot", "Slashdot", "https://rss.slashdot.org/Slashdot/slashdotMain", "rss.slashdot.org", "technology", article_domains=("slashdot.org",),
               fetch_interval_minutes=30, candidate_url="http://rss.slashdot.org/Slashdot/slashdotMain"),
    FeedSource("bbc_football", "BBC Sport Football", "https://feeds.bbci.co.uk/sport/football/rss.xml", "feeds.bbci.co.uk", "football", article_domains=("bbc.co.uk", "bbc.com"), geographic_relevance="United Kingdom"),
    FeedSource("guardian_football", "The Guardian Football", "https://www.theguardian.com/football/rss", "www.theguardian.com", "football", geographic_relevance="United Kingdom"),
    FeedSource("forbes_business", "Forbes Business", "https://www.forbes.com/business/feed/", "www.forbes.com", "business"),
    FeedSource("bbc_business", "BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml", "feeds.bbci.co.uk", "business", article_domains=("bbc.co.uk", "bbc.com"), geographic_relevance="United Kingdom"),
    FeedSource("the_irrawaddy", "The Irrawaddy", "https://www.irrawaddy.com/feed", "www.irrawaddy.com", "myanmar", language="en", geographic_relevance="Myanmar"),
    FeedSource("gnlm", "Global New Light of Myanmar", "https://www.gnlm.com.mm/feed/rss/", "www.gnlm.com.mm", "myanmar", language="en", geographic_relevance="Myanmar"),
    FeedSource("nikkei_asia", "Nikkei Asia", "https://asia.nikkei.com/rss/feed/nar", "asia.nikkei.com", "business", geographic_relevance="Asia-Pacific"),
    FeedSource("coindesk", "CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/", "www.coindesk.com", "crypto"),
    FeedSource("cointelegraph", "Cointelegraph", "https://cointelegraph.com/rss", "cointelegraph.com", "crypto"),
    FeedSource("decrypt", "Decrypt", "https://decrypt.co/feed", "decrypt.co", "crypto"),
    FeedSource("sciencedaily_psychology", "ScienceDaily Psychology", "https://www.sciencedaily.com/rss/mind_brain/psychology.xml", "www.sciencedaily.com", "psychology"),
    FeedSource("apa_news", "APA News", "https://www.apa.org/news/apa/rss.xml", "www.apa.org", "psychology"),
    FeedSource("apa_psycport", "APA PsycPORT", "https://www.apa.org/news/psycport/psycport-rss.xml", "www.apa.org", "psychology", external_article_urls=True),
    FeedSource("ht_horoscope", "Hindustan Times Horoscope", "https://www.hindustantimes.com/feeds/rss/astrology/horoscope/rssfeed.xml", "www.hindustantimes.com", "horoscope", geographic_relevance="India"),
    FeedSource("ht_astrology", "Hindustan Times Astrology", "https://www.hindustantimes.com/feeds/rss/astrology/rssfeed.xml", "www.hindustantimes.com", "horoscope", geographic_relevance="India"),
    FeedSource("e27", "e27", "https://e27.co/index_wp.php/feed", "e27.co", "business", ("technology",),
               geographic_relevance="Asia-Pacific", enabled=False,
               disabled_reason="http_403_publisher_access_unavailable"),
    FeedSource("the_diplomat", "The Diplomat", "https://thediplomat.com/feed", "thediplomat.com", "world", geographic_relevance="Asia-Pacific"),
    FeedSource("aba_journal", "ABA Journal", "https://feeds.feedburner.com/abajournal/dailynews", "feeds.feedburner.com", "world", article_domains=("abajournal.com",), geographic_relevance="United States"),
    FeedSource(
        "global_voices", "Global Voices", "https://globalvoices.org/feed/",
        "globalvoices.org", "world", usage_basis="CC BY 3.0",
        license_url="https://creativecommons.org/licenses/by/3.0/",
        commercial_ai_summary_allowed=True,
        permission_status="verified_publisher_default",
        attribution_required=True, image_reuse_allowed=False,
        permission_evidence_reference=(
            "https://globalvoices.org/about/global-voices-attribution-policy/ | "
            "https://globalvoices.org/about/global-voices-policy-on-ai/"
        ),
        permission_verified_at="2026-12-02T05:22:45Z",
        source_policy_version="republishing:2025-04-09;ai:2026-09-09",
        publisher_summary_only=True,
        third_party_author_names=("Connectas",),
        provenance_type="publisher_journalism",
    ),
    FeedSource(
        "govuk_fcdo", "UK Foreign, Commonwealth & Development Office",
        "https://www.gov.uk/search/news-and-communications.atom?"
        "organisations%5B%5D=foreign-commonwealth-development-office",
        "www.gov.uk", "world", geographic_relevance="United Kingdom",
        usage_basis="Open Government Licence v3.0",
        license_url=(
            "https://www.nationalarchives.gov.uk/doc/"
            "open-government-licence/version/3/"
        ),
        commercial_ai_summary_allowed=True,
        permission_status="verified_publisher_default",
        attribution_required=True, image_reuse_allowed=False,
        permission_evidence_reference=(
            "https://www.gov.uk/help/terms-conditions | "
            "https://www.gov.uk/help/reuse-govuk-content | "
            "https://www.nationalarchives.gov.uk/doc/"
            "open-government-licence/version/3/"
        ),
        permission_verified_at="2026-12-03T04:21:01Z",
        source_policy_version="govuk-terms:accessed-2026-12-03;ogl-v3.0",
        publisher_summary_only=True,
        provenance_type="official_government_communication",
    ),
    FeedSource(
        "dvb_english", "DVB English", "https://english.dvb.no/feed/",
        "english.dvb.no", "myanmar", enabled=False,
        candidate_url="https://english.dvb.no/feed/",
        disabled_reason="commercial_ai_permission_unverified",
        geographic_relevance="Myanmar",
    ),
    FeedSource(
        "myanmar_now_english", "Myanmar Now English",
        "https://myanmar-now.org/en/feed/", "myanmar-now.org", "myanmar",
        enabled=False, candidate_url="https://myanmar-now.org/en/feed/",
        disabled_reason="commercial_ai_permission_unverified",
        geographic_relevance="Myanmar",
    ),
    FeedSource(
        "cryptoslate", "CryptoSlate", "https://cryptoslate.com/feed/",
        "cryptoslate.com", "crypto", enabled=False,
        candidate_url="https://cryptoslate.com/feed/",
        disabled_reason="commercial_ai_permission_unverified",
    ),
    FeedSource(
        "voa_burmese_myanmar", "VOA Burmese — Myanmar",
        "https://burmese.voanews.com/api/zb_u_l-vomx-tpeqrjy",
        "burmese.voanews.com", "myanmar", language="my",
        geographic_relevance="Myanmar", enabled=False,
        disabled_reason="official_feed_stale_and_item_origin_not_machine_verifiable",
        usage_basis="VOA-exclusive U.S. federal government work (public domain)",
        license_url="https://www.voanews.com/p/5338.html",
        commercial_ai_summary_allowed=True,
        permission_status="verified_publisher_default",
        attribution_required=True, image_reuse_allowed=False,
        permission_evidence_reference=(
            "https://www.voanews.com/p/5338.html | "
            "https://www.usagm.gov/work-with-us/content-requests/voa/"
        ),
        permission_verified_at="2026-12-03T04:21:01Z",
        source_policy_version="voa-terms:accessed-2026-12-03",
        item_rights_verification_required=True,
        publisher_summary_only=True,
    ),
    FeedSource(
        "voa_burmese_world", "VOA Burmese — World",
        "https://burmese.voanews.com/api/z_yuil-vomx-tpevrjm",
        "burmese.voanews.com", "world", language="my", enabled=False,
        disabled_reason="official_feed_stale_and_item_origin_not_machine_verifiable",
        usage_basis="VOA-exclusive U.S. federal government work (public domain)",
        license_url="https://www.voanews.com/p/5338.html",
        commercial_ai_summary_allowed=True,
        permission_status="verified_publisher_default",
        attribution_required=True, image_reuse_allowed=False,
        permission_evidence_reference=(
            "https://www.voanews.com/p/5338.html | "
            "https://www.usagm.gov/work-with-us/content-requests/voa/"
        ),
        permission_verified_at="2026-12-03T04:21:01Z",
        source_policy_version="voa-terms:accessed-2026-12-03",
        item_rights_verification_required=True,
        publisher_summary_only=True,
    ),
    FeedSource(
        "wikinews_world", "Wikinews",
        "https://en.wikinews.org/w/index.php?categories=Published&count=15&"
        "feed=rss&namespace=0&notcategories=No+publish%7CArchived%7C"
        "AutoArchived%7Cdisputed&ordermethod=categoryadd&stablepages=only&"
        "title=Special%3ANewsFeed",
        "en.wikinews.org", "world", enabled=False,
        disabled_reason="official_feed_unavailable",
        usage_basis="CC BY 4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        commercial_ai_summary_allowed=True,
        permission_status="verified_publisher_default",
        attribution_required=True, image_reuse_allowed=False,
        permission_evidence_reference=(
            "https://en.wikinews.org/wiki/Wikinews:Copyright | "
            "https://en.wikinews.org/wiki/Wikinews:Syndication"
        ),
        permission_verified_at="2026-12-03T04:21:01Z",
        source_policy_version="wikinews-copyright:accessed-2026-12-03",
        publisher_summary_only=True,
    ),
    FeedSource(
        "sec_press_releases", "U.S. Securities and Exchange Commission",
        "https://www.sec.gov/rss/news/press.xml", "www.sec.gov", "business",
        secondary_categories=("crypto",), geographic_relevance="United States",
        enabled=False,
        disabled_reason="publisher_feed_access_unavailable_and_no_fresh_items",
        usage_basis="U.S. federal government work / SEC public information",
        license_url="https://www.sec.gov/about/privacy-information",
        commercial_ai_summary_allowed=True,
        permission_status="verified_publisher_default",
        attribution_required=True, image_reuse_allowed=False,
        permission_evidence_reference=(
            "https://www.sec.gov/about/privacy-information | "
            "https://www.sec.gov/about/webmaster-frequently-asked-questions"
        ),
        permission_verified_at="2026-12-03T04:21:01Z",
        source_policy_version="sec-reuse:accessed-2026-12-03",
        publisher_summary_only=True,
    ),
)

if len(SOURCES) != 40 or len({source.source_id for source in SOURCES}) != 40:
    raise RuntimeError("RSS registry must contain 40 unique source IDs")


def source_licensing_metadata(source: FeedSource) -> dict:
    """Return public, approval-bound licensing metadata for one source."""
    return {
        "source_id": source.source_id,
        "usage_basis": source.usage_basis,
        "license_url": source.license_url,
        "commercial_ai_summary_allowed": source.commercial_ai_summary_allowed,
        "permission_status": source.permission_status,
        "attribution_required": source.attribution_required,
        "image_reuse_allowed": source.image_reuse_allowed,
        "permission_evidence_reference": source.permission_evidence_reference,
        "permission_verified_at": source.permission_verified_at,
        "source_policy_version": source.source_policy_version,
        "item_rights_verification_required": source.item_rights_verification_required,
        "publisher_summary_only": source.publisher_summary_only,
        "third_party_author_names": list(source.third_party_author_names),
        "provenance_type": source.provenance_type,
    }


def commercial_ai_source_exclusion(source: FeedSource) -> str | None:
    """Fail closed unless commercial summary permission is documented."""
    if not source.enabled:
        return source.disabled_reason or "source_disabled"
    if source.permission_status not in {"verified", "verified_publisher_default"}:
        return "commercial_ai_permission_unverified"
    if not source.commercial_ai_summary_allowed:
        return "commercial_ai_summary_not_allowed"
    if not all((source.usage_basis, source.license_url,
                source.permission_evidence_reference, source.permission_verified_at,
                source.source_policy_version)):
        return "commercial_ai_permission_metadata_incomplete"
    return None


def article_licensing_metadata(source: FeedSource, *, item_license_url: str | None,
                               item_rights_text: str | None = None,
                               third_party_text: bool = False) -> tuple[dict, str | None]:
    """Bind source permission and any required item-level rights evidence."""
    exclusion = commercial_ai_source_exclusion(source)
    normalized_item_license = (item_license_url or "").strip() or None
    normalized_rights = " ".join(str(item_rights_text or "").split()) or None
    restrictive_rights = any(marker in (normalized_rights or "").casefold() for marker in (
        "all rights reserved", "no derivatives", "non-commercial", "noncommercial",
        "may not be reproduced", "permission required",
    ))
    if not exclusion and third_party_text:
        exclusion = "third_party_text_rights_unverified"
    if not exclusion and restrictive_rights:
        exclusion = "item_rights_override_restrictive"
    if (not exclusion and normalized_item_license
            and normalized_item_license.rstrip("/") != (source.license_url or "").rstrip("/")):
        exclusion = "item_license_override_unverified"
    if not exclusion and source.item_rights_verification_required:
        expected = (source.license_url or "").rstrip("/")
        observed = (normalized_item_license or "").rstrip("/")
        if not observed or observed != expected:
            exclusion = "item_rights_unverified"
    metadata = {
        **source_licensing_metadata(source),
        "item_license_url": normalized_item_license,
        "item_rights_text": normalized_rights,
        "item_rights_verified": exclusion is None,
        "image_rights_status": (
            "verified" if source.image_reuse_allowed else "excluded_third_party_or_unverified"
        ),
        "adaptation_disclosure": "AI-generated Burmese summary adapted from the linked original.",
    }
    return metadata, exclusion


def stored_story_commercial_ai_exclusion(story: dict) -> str | None:
    """Validate a persisted story before hosted commercial generation.

    The current news schema does not persist item-level licensing evidence, so
    conditional sources remain unavailable to generation until that metadata
    has a reviewed database home.
    """
    publisher = str(story.get("source") or "").casefold().strip()
    matches = [source for source in SOURCES if source.name.casefold() == publisher]
    if len(matches) != 1:
        return "publisher_not_in_licensing_registry"
    source = matches[0]
    exclusion = commercial_ai_source_exclusion(source)
    if exclusion:
        return exclusion
    required = {
        "source_id": source.source_id,
        "usage_basis": source.usage_basis,
        "license_url": source.license_url,
        "permission_status": source.permission_status,
        "permission_evidence_reference": source.permission_evidence_reference,
        "source_policy_version": source.source_policy_version,
    }
    if any(story.get(key) != value for key, value in required.items()):
        return "stored_licensing_metadata_missing_or_stale"
    try:
        stored_verified_at = datetime.fromisoformat(
            str(story.get("permission_verified_at") or "").replace("Z", "+00:00")
        ).astimezone(timezone.utc)
        current_verified_at = datetime.fromisoformat(
            str(source.permission_verified_at or "").replace("Z", "+00:00")
        ).astimezone(timezone.utc)
    except (TypeError, ValueError):
        return "stored_licensing_metadata_missing_or_stale"
    if stored_verified_at != current_verified_at:
        return "stored_licensing_metadata_missing_or_stale"
    if story.get("attribution_author") != story.get("author"):
        return "stored_attribution_author_mismatch"
    if story.get("attribution_source_url") != story.get("url"):
        return "stored_attribution_url_mismatch"
    if story.get("adaptation_disclosure") != (
            "AI-generated Burmese summary adapted from the linked original."):
        return "stored_adaptation_disclosure_missing"
    if (not source.image_reuse_allowed
            and story.get("image_rights_status") != "excluded_third_party_or_unverified"):
        return "stored_image_rights_invalid"
    return None


def stored_story_attribution(story: dict) -> tuple[dict, dict]:
    """Return UI/provider metadata only after durable fields pass validation."""
    exclusion = stored_story_commercial_ai_exclusion(story)
    if exclusion:
        raise ValueError(exclusion)
    source = next(item for item in SOURCES if item.source_id == story["source_id"])
    licensing = {
        **source_licensing_metadata(source),
        "item_license_url": None,
        "item_rights_text": None,
        "item_rights_verified": True,
        "image_rights_status": story["image_rights_status"],
        "adaptation_disclosure": story["adaptation_disclosure"],
    }
    attribution = {
        "publisher": story["source"],
        "author": story.get("attribution_author"),
        "original_url": story["attribution_source_url"],
        "license_url": story["license_url"],
        "adaptation_disclosure": story["adaptation_disclosure"],
    }
    return licensing, attribution

HEALTH: dict[str, dict] = {s.source_id: {"last_attempt": None, "last_success": None,
    "last_http_status": None, "failure_category": "not_checked", "parsed": 0,
    "inserted": 0, "duplicates": 0, "rejected": 0,
    "retry_after_epoch": None} for s in SOURCES}
_HEALTH_LOCK = threading.Lock()
HEALTH_PATH = Path(tempfile.gettempdir()) / "nay-thit-staging-rss-health-v1.json"
COOLDOWN_SECONDS = {"http_403": 21600, "http_404": 21600, "http_410": 21600,
                    "rate_limited": 900, "network_error": 300, "malformed_feed": 3600}


def load_health() -> None:
    """Restore only public feed-health metadata between one-shot CLI runs."""
    try:
        saved = json.loads(HEALTH_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return
    with _HEALTH_LOCK:
        for source_id, state in saved.items():
            if source_id in HEALTH and isinstance(state, dict):
                HEALTH[source_id].update({key: state[key] for key in HEALTH[source_id] if key in state})


def save_health() -> None:
    """Atomically persist bounded counters/cooldowns; never stores feed contents or secrets."""
    with _HEALTH_LOCK:
        payload = json.dumps(HEALTH, sort_keys=True)
    fd, temp_path = tempfile.mkstemp(prefix="nay-thit-rss-", dir=str(HEALTH_PATH.parent))
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write(payload)
        os.replace(temp_path, HEALTH_PATH)
        os.chmod(HEALTH_PATH, 0o600)
    finally:
        try:
            os.unlink(temp_path)
        except FileNotFoundError:
            pass


def record_health(source_id: str, *, attempted: datetime, http_status: int | None,
                  failure_category: str | None, parsed: int = 0, inserted: int = 0,
                  duplicates: int = 0, rejected: int = 0,
                  retry_after_seconds: float | None = None) -> None:
    with _HEALTH_LOCK:
        state = HEALTH[source_id]
        state.update(last_attempt=attempted.isoformat(), last_http_status=http_status,
                     failure_category=failure_category or "none", parsed=parsed,
                     inserted=inserted, duplicates=duplicates, rejected=rejected)
        seconds = COOLDOWN_SECONDS.get(f"http_{http_status}") if http_status else None
        if http_status == 429:
            seconds = COOLDOWN_SECONDS["rate_limited"]
        elif http_status is not None and http_status >= 500:
            seconds = 600
        if failure_category == "rate_limited":
            requested_cooldown = min(24 * 60 * 60, max(0, retry_after_seconds or 0))
            seconds = max(COOLDOWN_SECONDS["rate_limited"], requested_cooldown)
        elif failure_category in {"network_error", "dns_failure", "timeout"}:
            seconds = COOLDOWN_SECONDS["network_error"]
        elif failure_category in {"malformed_feed", "empty_or_oversized_feed"}:
            seconds = COOLDOWN_SECONDS["malformed_feed"]
        state["retry_after_epoch"] = time.time() + seconds if failure_category and seconds else None
        if failure_category is None:
            state["last_success"] = attempted.isoformat()
