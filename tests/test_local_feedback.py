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
