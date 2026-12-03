from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from app.routes import briefings
from app.services import retention


class Rpc:
    def __init__(self, owner, name, params): self.owner, self.name, self.params = owner, name, params
    def execute(self):
        self.owner.calls.append((self.name, self.params))
        return SimpleNamespace(data=self.owner.responses.get(self.name, True))


class Bucket:
    def __init__(self, owner): self.owner = owner
    def remove(self, paths):
        self.owner.removed.append(paths)
        if self.owner.storage_error: raise RuntimeError("private storage failure")


class Storage:
    def __init__(self, owner): self.owner = owner
    def from_(self, bucket):
        assert bucket == "briefings"
        return Bucket(self.owner)


class Database:
    def __init__(self):
        self.calls, self.removed, self.responses = [], [], {}
        self.storage_error = False
        self.storage = Storage(self)
    def rpc(self, name, params): return Rpc(self, name, params)


def job(kind="news_excerpt"):
    return {
        "id": "11111111-1111-4111-8111-111111111111",
        "job_type": kind,
        "lease_token": "22222222-2222-4222-8222-222222222222",
        "owner_id": "33333333-3333-4333-8333-333333333333" if "audio" in kind else None,
        "storage_path": "33333333-3333-4333-8333-333333333333/day/file.mp3" if "audio" in kind else None,
    }


def test_database_redaction_completes_without_storage(monkeypatch):
    database = Database()
    monkeypatch.setattr(retention, "admin_supabase", database)
    assert retention.process_content_retention_job(job()) is True
    assert database.removed == []
    assert database.calls[-1][0] == "complete_content_retention_job"
    assert database.calls[-1][1]["p_storage_deleted"] is False


def test_audio_uses_storage_api_then_completes(monkeypatch):
    database = Database()
    monkeypatch.setattr(retention, "admin_supabase", database)
    monkeypatch.setattr(retention, "account_is_active", lambda _: True)
    assert retention.process_content_retention_job(job("briefing_audio")) is True
    assert database.removed == [[job("briefing_audio")["storage_path"]]]
    assert database.calls[-1][1]["p_storage_deleted"] is True


def test_storage_failure_is_retryable_and_account_deletion_has_priority(monkeypatch):
    database = Database(); database.storage_error = True
    monkeypatch.setattr(retention, "admin_supabase", database)
    monkeypatch.setattr(retention, "account_is_active", lambda _: True)
    assert retention.process_content_retention_job(job("briefing_audio")) is False
    assert database.calls[-1][0] == "fail_content_retention_job"
    assert database.calls[-1][1]["p_error_code"] == "storage_delete_failed"

    database = Database()
    monkeypatch.setattr(retention, "admin_supabase", database)
    monkeypatch.setattr(retention, "account_is_active", lambda _: False)
    assert retention.process_content_retention_job(job("briefing_audio")) is False
    assert database.removed == []
    assert database.calls[-1][1]["p_error_code"] == "account_deletion_priority"


def test_unsafe_audio_path_is_never_deleted(monkeypatch):
    database = Database()
    monkeypatch.setattr(retention, "admin_supabase", database)
    unsafe = job("orphan_audio"); unsafe["storage_path"] = unsafe["owner_id"] + "/../other.mp3"
    assert retention.process_content_retention_job(unsafe) is False
    assert database.removed == []
    assert database.calls[-1][1]["p_error_code"] == "unsafe_storage_path"


def test_provider_temp_cleanup_is_bounded_and_requires_full_day(monkeypatch, tmp_path):
    old = tmp_path / "morning-brief-old"; old.mkdir()
    recent = tmp_path / "morning-brief-recent"; recent.mkdir()
    unrelated = tmp_path / "other"; unrelated.mkdir()
    now = datetime.now(timezone.utc).timestamp()
    old_time = now - 90000
    old.touch(); Path(old).chmod(0o700)
    import os
    os.utime(old, (old_time, old_time))
    monkeypatch.setattr(retention.tempfile, "gettempdir", lambda: str(tmp_path))
    assert retention.purge_temporary_provider_files(now=now) == 1
    assert not old.exists() and recent.exists() and unrelated.exists()


def test_api_availability_blocks_signing_before_cleanup(monkeypatch):
    now = datetime.now(timezone.utc)
    row = {
        "audio_url": "owner/day/file.mp3", "script": "private script",
        "source_metadata": {"sections": []}, "chapters": [],
        "content_expires_at": (now - timedelta(seconds=1)).isoformat(),
        "audio_expires_at": (now - timedelta(seconds=1)).isoformat(),
    }
    monkeypatch.setattr(briefings, "briefing_permissions_active", lambda _: True)
    result = briefings.apply_briefing_availability(row)
    assert result["availability"] == "expired"
    assert result["audio_url"] is None and result["script"] is None
    assert result["audio_available"] is False and result["content_available"] is False


def test_revocation_blocks_new_artifact_but_null_expiry_preserves_history(monkeypatch):
    row = {"audio_url": "owner/day/file.mp3", "script": "legacy", "source_metadata": {}}
    monkeypatch.setattr(briefings, "briefing_permissions_active", lambda _: True)
    legacy = briefings.apply_briefing_availability(row)
    assert legacy["availability"] == "available" and legacy["script"] == "legacy"
    monkeypatch.setattr(briefings, "briefing_permissions_active", lambda _: False)
    revoked = briefings.apply_briefing_availability(row)
    assert revoked["availability"] == "rights_unavailable"
    assert revoked["audio_url"] is None and revoked["script"] is None
