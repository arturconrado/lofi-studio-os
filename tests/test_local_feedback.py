import uuid

import pytest
from fastapi import HTTPException

from studio import local_api
from studio.local_harness import local_learnings


class Jobs:
    def __init__(self, job):
        self.job = job
        self.updated = None

    def get(self, job_id):
        return self.job

    def update(self, job, **values):
        self.updated = values


def test_completed_generated_music_feedback_is_saved_and_retrieved(tmp_path, monkeypatch):
    job = {'id': str(uuid.uuid4()), 'title': 'Natal na janela', 'status': 'COMPLETED',
           'spec': {'audio_mode': 'upload', 'theme': 'Natal na janela'},
           'outputs': [{'kind': 'music'}]}
    jobs = Jobs(job)
    monkeypatch.setattr(local_api, 'ROOT', tmp_path)
    monkeypatch.setattr(local_api, 'jobs', jobs)

    result = local_api.save_editorial_feedback(uuid.UUID(job['id']), local_api.EditorialFeedback(
        feedback='Manter o lo-fi como base; sinos de Natal discretos, sem virar jingle.'))

    assert result['saved'] is True
    assert jobs.updated['editorial_feedback'].startswith('Manter o lo-fi')
    learned = local_learnings(tmp_path, 'Natal tranquilo')
    assert learned[0]['source_ids'] == [job['id']]


def test_feedback_is_rejected_before_music_production_is_complete(tmp_path, monkeypatch):
    job = {'id': str(uuid.uuid4()), 'title': 'Natal na janela', 'status': 'RUNNING',
           'spec': {'audio_mode': 'upload', 'theme': 'Natal na janela'}, 'outputs': []}
    monkeypatch.setattr(local_api, 'ROOT', tmp_path)
    monkeypatch.setattr(local_api, 'jobs', Jobs(job))

    with pytest.raises(HTTPException, match='feedback de estilo'):
        local_api.save_editorial_feedback(uuid.UUID(job['id']), local_api.EditorialFeedback(
            feedback='Manter o lo-fi como base; sinos discretos.'))


def test_openrouter_settings_persist_without_returning_the_key(tmp_path, monkeypatch):
    path = tmp_path / 'settings.json'
    monkeypatch.setattr(local_api, 'SETTINGS_FILE', path)
    monkeypatch.delenv('OPENROUTER_API_KEY', raising=False)
    secret = 'sk-or-test-secret'

    result = local_api.update_settings(local_api.Config(key=secret, model='google/lyria-3-pro-preview'))

    assert result == {'key_configured': True, 'model': 'google/lyria-3-pro-preview'}
    assert secret not in str(result)
    assert local_api.settings() == {'key': secret, 'model': 'google/lyria-3-pro-preview'}
    assert path.stat().st_mode & 0o777 == 0o600

    local_api.update_settings(local_api.Config(key='', model='google/lyria-3-clip-preview'))
    assert local_api.settings() == {'key': secret, 'model': 'google/lyria-3-clip-preview'}


def test_environment_key_is_not_copied_to_local_settings_file(tmp_path, monkeypatch):
    path = tmp_path / 'settings.json'
    monkeypatch.setattr(local_api, 'SETTINGS_FILE', path)
    monkeypatch.setenv('OPENROUTER_API_KEY', 'environment-only-secret')

    result = local_api.update_settings(local_api.Config(key='', model='google/lyria-3-pro-preview'))

    assert result['key_configured'] is True
    assert local_api.settings()['key'] == 'environment-only-secret'
    assert 'environment-only-secret' not in path.read_text()
