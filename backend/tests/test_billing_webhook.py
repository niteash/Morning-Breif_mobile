from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.routes import billing


def query_result(data):
    query = Mock()
    query.select.return_value = query
    query.insert.return_value = query
    query.eq.return_value = query
    query.limit.return_value = query
    query.execute.return_value = SimpleNamespace(data=data)
    return query


def webhook_body(event_id, user_id):
    return {'event': {
        'id': event_id,
        'type': 'INITIAL_PURCHASE',
        'app_user_id': user_id,
        'environment': 'SANDBOX',
    }}


def test_late_event_uses_database_anonymized_identity(monkeypatch):
    user_id = str(uuid4())
    existing, insertion, persisted = query_result([]), query_result(None), query_result([{'app_user_id': None}])
    database = Mock()
    database.table.side_effect = [existing, insertion, persisted]
    process = Mock()
    monkeypatch.setattr(billing, 'admin_supabase', database)
    monkeypatch.setattr(billing, '_process_event', process)
    monkeypatch.setenv('REVENUECAT_WEBHOOK_AUTH', 'test-secret')

    with TestClient(app) as client:
        response = client.post('/api/v1/billing/revenuecat', json=webhook_body('late-event', user_id),
                               headers={'Authorization': 'Bearer test-secret'})

    assert response.status_code == 202
    assert response.json() == {'accepted': True, 'duplicate': False}
    insertion.insert.assert_called_once()
    assert insertion.insert.call_args.args[0]['app_user_id'] == user_id
    process.assert_not_called()


def test_active_event_schedules_only_persisted_database_identity(monkeypatch):
    user_id = str(uuid4())
    existing, insertion, persisted = query_result([]), query_result(None), query_result([{'app_user_id': user_id}])
    database = Mock()
    database.table.side_effect = [existing, insertion, persisted]
    process = Mock()
    monkeypatch.setattr(billing, 'admin_supabase', database)
    monkeypatch.setattr(billing, '_process_event', process)
    monkeypatch.setenv('REVENUECAT_WEBHOOK_AUTH', 'test-secret')

    with TestClient(app) as client:
        response = client.post('/api/v1/billing/revenuecat', json=webhook_body('active-event', user_id),
                               headers={'Authorization': 'Bearer test-secret'})

    assert response.status_code == 202
    process.assert_called_once_with('active-event', user_id)


def test_duplicate_anonymized_event_is_idempotent(monkeypatch):
    user_id = str(uuid4())
    existing = query_result([{
        'event_id': 'duplicate-event', 'app_user_id': None,
        'processed_at': None, 'error_code': None,
    }])
    database = Mock()
    database.table.return_value = existing
    process = Mock()
    monkeypatch.setattr(billing, 'admin_supabase', database)
    monkeypatch.setattr(billing, '_process_event', process)
    monkeypatch.setenv('REVENUECAT_WEBHOOK_AUTH', 'test-secret')

    with TestClient(app) as client:
        response = client.post('/api/v1/billing/revenuecat', json=webhook_body('duplicate-event', user_id),
                               headers={'Authorization': 'Bearer test-secret'})

    assert response.status_code == 202
    assert response.json() == {'accepted': True, 'duplicate': True}
    process.assert_not_called()
    existing.insert.assert_not_called()
