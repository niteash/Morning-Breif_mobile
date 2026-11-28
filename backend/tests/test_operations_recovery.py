from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.routes import operations


USER_ID = UUID('11111111-1111-4111-8111-111111111111')
REQUESTED_AT = datetime(2026, 11, 28, 8, 0, tzinfo=timezone.utc)


def test_exhausted_deletion_recovery_uses_exact_reviewed_identity(monkeypatch):
    database = Mock()
    database.rpc.return_value.execute.return_value = SimpleNamespace(data=True)
    monkeypatch.setattr(operations, 'admin_supabase', database)
    request = operations.ExhaustedDeletionRetry(user_id=USER_ID, requested_at=REQUESTED_AT)

    assert operations.retry_exhausted_account_deletion(request) == {'requeued': True}
    database.rpc.assert_called_once_with('retry_exhausted_account_deletion', {
        'p_user_id': str(USER_ID),
        'p_requested_at': REQUESTED_AT.isoformat(),
    })


def test_exhausted_deletion_recovery_fails_closed_on_state_mismatch(monkeypatch):
    database = Mock()
    database.rpc.return_value.execute.return_value = SimpleNamespace(data=False)
    monkeypatch.setattr(operations, 'admin_supabase', database)
    request = operations.ExhaustedDeletionRetry(user_id=USER_ID, requested_at=REQUESTED_AT)

    with pytest.raises(HTTPException) as rejected:
        operations.retry_exhausted_account_deletion(request)
    assert rejected.value.status_code == 409


def test_exhausted_deletion_recovery_requires_timezone():
    with pytest.raises(ValidationError):
        operations.ExhaustedDeletionRetry(
            user_id=USER_ID,
            requested_at=datetime(2026, 11, 28, 8, 0),
        )
