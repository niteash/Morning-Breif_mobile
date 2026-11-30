from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.services import generation_queue
from app.services.briefing.jobs import GenerationLimited


REQUEST_ID = '11111111-1111-4111-8111-111111111111'
OWNER_ID = '22222222-2222-4222-8222-222222222222'


def test_manual_trial_request_forces_fresh_audio_with_idempotency_key(monkeypatch):
    job = {
        'id': 'job-id', 'user_id': 'owner', 'briefing_date': '2026-11-23',
        'request_key': 'category-change-request', 'length': 'standard',
        'lease_token': 'lease-token',
    }
    database = Mock()
    database.rpc.return_value.execute.side_effect = [
        SimpleNamespace(data=job),
        SimpleNamespace(data=True),
        SimpleNamespace(data=True),
    ]
    generate = Mock(return_value=({'id': 'briefing-id'}, True))
    monkeypatch.setattr(generation_queue, 'admin_supabase', database)
    monkeypatch.setattr(generation_queue, 'collect_user_news', lambda _user: [{'stories': [{'title': 'Fresh'}]}])
    monkeypatch.setattr(generation_queue, 'get_trial', lambda _user: {'entitlement_kind': 'trial'})
    monkeypatch.setattr(generation_queue, 'generate_and_save', generate)

    assert generation_queue.process_one_request() is True
    assert generate.call_args.kwargs['regeneration_id'] == 'category-change-request'
    assert database.rpc.call_args.args[0] == 'finish_briefing_request'


def test_daily_limit_is_reported_as_a_specific_request_failure(monkeypatch):
    job = {
        'id': 'job-id', 'user_id': 'owner', 'briefing_date': '2026-11-23',
        'request_key': 'category-change-request', 'length': 'standard',
        'lease_token': 'lease-token',
    }
    database = Mock()
    database.rpc.return_value.execute.side_effect = [
        SimpleNamespace(data=job),
        SimpleNamespace(data=True),
        SimpleNamespace(data=True),
    ]
    monkeypatch.setattr(generation_queue, 'admin_supabase', database)
    monkeypatch.setattr(generation_queue, 'collect_user_news', lambda _user: [{'stories': [{'title': 'Fresh'}]}])
    monkeypatch.setattr(generation_queue, 'get_trial', lambda _user: {'entitlement_kind': 'trial'})
    monkeypatch.setattr(generation_queue, 'generate_and_save', Mock(side_effect=GenerationLimited()))

    assert generation_queue.process_one_request() is True
    name, params = database.rpc.call_args.args
    assert name == 'fail_briefing_request'
    assert params['p_error_code'] == 'generation_limit_reached'


def test_stale_request_cancellation_sends_all_reviewed_identity_guards(monkeypatch):
    database = Mock()
    database.rpc.return_value.execute.return_value = SimpleNamespace(data=True)
    monkeypatch.setattr(generation_queue, 'admin_supabase', database)

    generation_queue.cancel_stale_queued_request(
        request_id=REQUEST_ID,
        user_id=OWNER_ID,
        briefing_date='2026-11-24',
    )

    database.rpc.assert_called_once_with('cancel_stale_briefing_request', {
        'p_id': REQUEST_ID,
        'p_user_id': OWNER_ID,
        'p_briefing_date': '2026-11-24',
    })


def test_stale_request_cancellation_fails_closed_on_guard_rejection(monkeypatch):
    database = Mock()
    database.rpc.return_value.execute.return_value = SimpleNamespace(data=False)
    monkeypatch.setattr(generation_queue, 'admin_supabase', database)

    with pytest.raises(generation_queue.StaleRequestCancellationRejected):
        generation_queue.cancel_stale_queued_request(
            request_id=REQUEST_ID,
            user_id=OWNER_ID,
            briefing_date='2026-11-24',
        )


@pytest.mark.parametrize('field,value', [
    ('request_id', 'not-a-uuid'),
    ('user_id', 'not-a-uuid'),
    ('briefing_date', '24-11-2026'),
])
def test_stale_request_cancellation_rejects_invalid_identity_before_rpc(
    monkeypatch, field, value,
):
    database = Mock()
    monkeypatch.setattr(generation_queue, 'admin_supabase', database)
    values = {
        'request_id': REQUEST_ID,
        'user_id': OWNER_ID,
        'briefing_date': '2026-11-24',
    }
    values[field] = value

    with pytest.raises(ValueError, match='Invalid stale request cancellation identity'):
        generation_queue.cancel_stale_queued_request(**values)

    database.rpc.assert_not_called()
