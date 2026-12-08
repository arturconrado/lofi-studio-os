import uuid

import pytest
from fastapi import HTTPException

from studio import local_api
from studio.local_harness import local_learnings, music_brief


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


def test_local_music_direction_skill_keeps_user_choices_and_selected_duration():
    from studio.music_direction import composition_request

    spec = {'title': 'Dusty Rhodes', 'theme': 'Late-night lo-fi', 'seconds': 30,
            'music_brief': 'A 30-second lo-fi hip hop instrumental: dusty vinyl drums at 85 BPM, '
                           'a warm Rhodes chord loop in D minor, and a mellow bassline. No vocals.'}
    plan = {'memory': {'items': []}}
    brief = music_brief(spec, plan)
    prompt = composition_request({'title': spec['title'], 'theme': spec['theme'],
                                  'seconds': spec['seconds'], 'music_brief': brief}, 1)['prompt']

    assert 'translate it into a concise, idiomatic English music-production direction' in prompt
    assert '85 BPM' in prompt
    assert 'Rhodes chord loop in D minor' in prompt
    assert 'mellow bassline' in prompt and 'No vocals.' in prompt
    assert 'Complete around 30 seconds' in prompt


@pytest.mark.parametrize(('theme', 'expected'), [
    ('Lo-fi de Ano Novo', 'reflective passage into quiet hope'),
    ('Lo-fi para o Carnaval', 'pandeiro- or tamborim-inspired accents'),
])
def test_music_direction_skill_translates_themes_into_restrained_musical_cues(theme, expected):
    brief = music_brief({'title': 'Faixa nova', 'theme': theme, 'seconds': 120, 'music_brief': ''},
                        {'memory': {'items': []}})

    assert expected in brief
    assert 'override explicit musical choices' in brief.casefold()
